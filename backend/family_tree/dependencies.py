from collections.abc import Callable
from dataclasses import dataclass
from functools import cache, partial
from pathlib import Path

from django.conf import settings

from family_tree.adapters.demo.bundled import BundledDemoFamily
from family_tree.adapters.gedcom.reader import GedcomReader
from family_tree.adapters.gedcom.registry import writer_for
from family_tree.adapters.identity.development import DevelopmentIdentity
from family_tree.adapters.identity.development import write_development_identity as write_identity_files
from family_tree.adapters.identity.tokens import JwtTokenVerifier, signing_keys_at
from family_tree.adapters.persistence.exported_trees import DjangoExportedTrees
from family_tree.adapters.persistence.gate import (
    ONE_EXPORT_AT_A_TIME,
    ONE_FILE_READ_AT_A_TIME,
    PostgresInterchangeGate,
)
from family_tree.adapters.persistence.graph import PostgresKinshipGraph
from family_tree.adapters.persistence.health import is_database_reachable
from family_tree.adapters.persistence.members import DjangoMemberRepository
from family_tree.adapters.persistence.memberships import DjangoTreeMembershipRepository
from family_tree.adapters.persistence.meter import PostgresFamilyTreeMeter
from family_tree.adapters.persistence.people import DjangoPersonRepository
from family_tree.adapters.persistence.photos import DjangoPhotoStore
from family_tree.adapters.persistence.relationships import (
    DjangoParentLinkRepository,
    DjangoPartnershipRepository,
)
from family_tree.adapters.persistence.tree_invitations import DjangoTreeInvitationRepository
from family_tree.adapters.persistence.trees import DjangoFamilyTreeRepository
from family_tree.adapters.persistence.unit_of_work import DjangoUnitOfWork
from family_tree.domain.enums import Role
from family_tree.domain.ports import TokenVerifier
from family_tree.domain.services.charts import ChartService
from family_tree.domain.services.demo import DemoSandboxService
from family_tree.domain.services.family_trees import FamilyTreeService
from family_tree.domain.services.importing import DocumentImporter
from family_tree.domain.services.interchange_export import InterchangeExportService
from family_tree.domain.services.interchange_import import InterchangeImportService
from family_tree.domain.services.kinship import KinshipService
from family_tree.domain.services.members import MemberService
from family_tree.domain.services.memberships import TreeMembershipService
from family_tree.domain.services.people import PeopleService
from family_tree.domain.services.photos import PhotoService
from family_tree.domain.services.tree_invitations import TreeInvitationService

DATABASE_ALIAS = "default"


@dataclass(frozen=True, slots=True, kw_only=True)
class Container:
    token_verifier: TokenVerifier
    family_trees: FamilyTreeService
    memberships: TreeMembershipService
    invitations: TreeInvitationService
    people: PeopleService
    kinship: KinshipService
    charts: ChartService
    photos: PhotoService
    interchange_import: InterchangeImportService
    interchange_export: InterchangeExportService
    demo: DemoSandboxService
    members: MemberService
    database_probe: Callable[[], bool]


@dataclass(frozen=True, slots=True, kw_only=True)
class _Adapters:
    unit_of_work: DjangoUnitOfWork
    trees: DjangoFamilyTreeRepository
    memberships: DjangoTreeMembershipRepository
    invitations: DjangoTreeInvitationRepository
    members: DjangoMemberRepository
    people: DjangoPersonRepository
    parent_links: DjangoParentLinkRepository
    partnerships: DjangoPartnershipRepository
    photos: DjangoPhotoStore
    graph: PostgresKinshipGraph
    meter: PostgresFamilyTreeMeter
    file_reading_gate: PostgresInterchangeGate
    export_gate: PostgresInterchangeGate
    exported_trees: DjangoExportedTrees


@cache
def container() -> Container:
    adapters = _adapters(DATABASE_ALIAS)
    family_tree_service = _family_tree_service(adapters)
    return Container(
        token_verifier=_token_verifier(),
        family_trees=family_tree_service,
        memberships=_tree_membership_service(adapters, family_tree_service),
        invitations=_tree_invitation_service(adapters, family_tree_service),
        people=_people_service(adapters, family_tree_service),
        kinship=_kinship_service(adapters, family_tree_service),
        charts=ChartService(
            family_tree_service=family_tree_service, people=adapters.people, graph=adapters.graph
        ),
        photos=PhotoService(
            unit_of_work=adapters.unit_of_work,
            family_tree_service=family_tree_service,
            people=adapters.people,
            photos=adapters.photos,
        ),
        interchange_import=_interchange_import_service(adapters, family_tree_service),
        interchange_export=_interchange_export_service(adapters, family_tree_service),
        demo=_demo_sandbox_service(adapters),
        members=MemberService(unit_of_work=adapters.unit_of_work, members=adapters.members),
        database_probe=partial(is_database_reachable, DATABASE_ALIAS),
    )


def write_development_identity(
    directory: Path, *, issuer: str, audience: str, role: Role, subject: str
) -> None:
    write_identity_files(
        directory, DevelopmentIdentity(issuer=issuer, audience=audience, role=role, subject=subject)
    )


def _adapters(database_alias: str) -> _Adapters:
    return _Adapters(
        unit_of_work=DjangoUnitOfWork(database_alias),
        trees=DjangoFamilyTreeRepository(database_alias),
        memberships=DjangoTreeMembershipRepository(database_alias),
        invitations=DjangoTreeInvitationRepository(database_alias),
        members=DjangoMemberRepository(database_alias),
        people=DjangoPersonRepository(database_alias),
        parent_links=DjangoParentLinkRepository(database_alias),
        partnerships=DjangoPartnershipRepository(database_alias),
        photos=DjangoPhotoStore(database_alias),
        graph=PostgresKinshipGraph(database_alias),
        meter=PostgresFamilyTreeMeter(database_alias),
        file_reading_gate=PostgresInterchangeGate(database_alias, ONE_FILE_READ_AT_A_TIME),
        export_gate=PostgresInterchangeGate(database_alias, ONE_EXPORT_AT_A_TIME),
        exported_trees=DjangoExportedTrees(database_alias),
    )


def _token_verifier() -> JwtTokenVerifier:
    return JwtTokenVerifier(
        keys=signing_keys_at(settings.IDENTITY_JWKS_URL),
        issuer=settings.IDENTITY_ISSUER,
        audience=settings.IDENTITY_AUDIENCE,
    )


def _tree_membership_service(
    adapters: _Adapters, family_tree_service: FamilyTreeService
) -> TreeMembershipService:
    return TreeMembershipService(
        unit_of_work=adapters.unit_of_work,
        family_tree_service=family_tree_service,
        trees=adapters.trees,
        memberships=adapters.memberships,
        members=adapters.members,
        invitations=adapters.invitations,
    )


def _tree_invitation_service(
    adapters: _Adapters, family_tree_service: FamilyTreeService
) -> TreeInvitationService:
    return TreeInvitationService(
        unit_of_work=adapters.unit_of_work,
        family_tree_service=family_tree_service,
        trees=adapters.trees,
        memberships=adapters.memberships,
        members=adapters.members,
        invitations=adapters.invitations,
        people=adapters.people,
    )


def _people_service(adapters: _Adapters, family_tree_service: FamilyTreeService) -> PeopleService:
    return PeopleService(
        unit_of_work=adapters.unit_of_work,
        family_tree_service=family_tree_service,
        people=adapters.people,
        parent_links=adapters.parent_links,
        partnerships=adapters.partnerships,
        photos=adapters.photos,
    )


def _importer(adapters: _Adapters) -> DocumentImporter:
    return DocumentImporter(
        people=adapters.people,
        parent_links=adapters.parent_links,
        partnerships=adapters.partnerships,
        photos=adapters.photos,
    )


def _family_tree_service(adapters: _Adapters) -> FamilyTreeService:
    return FamilyTreeService(
        unit_of_work=adapters.unit_of_work,
        trees=adapters.trees,
        memberships=adapters.memberships,
        members=adapters.members,
        people=adapters.people,
        meter=adapters.meter,
    )


def _kinship_service(adapters: _Adapters, family_tree_service: FamilyTreeService) -> KinshipService:
    return KinshipService(
        unit_of_work=adapters.unit_of_work,
        family_tree_service=family_tree_service,
        people=adapters.people,
        parent_links=adapters.parent_links,
        partnerships=adapters.partnerships,
        graph=adapters.graph,
    )


def _interchange_import_service(
    adapters: _Adapters, family_tree_service: FamilyTreeService
) -> InterchangeImportService:
    return InterchangeImportService(
        unit_of_work=adapters.unit_of_work,
        family_tree_service=family_tree_service,
        gate=adapters.file_reading_gate,
        reader=GedcomReader(),
        importer=_importer(adapters),
    )


def _interchange_export_service(
    adapters: _Adapters, family_tree_service: FamilyTreeService
) -> InterchangeExportService:
    return InterchangeExportService(
        family_tree_service=family_tree_service,
        gate=adapters.export_gate,
        exported_trees=adapters.exported_trees,
        writer_for=writer_for,
    )


def _demo_sandbox_service(adapters: _Adapters) -> DemoSandboxService:
    return DemoSandboxService(
        unit_of_work=adapters.unit_of_work,
        trees=adapters.trees,
        demo_family=BundledDemoFamily(GedcomReader()),
        importer=_importer(adapters),
    )
