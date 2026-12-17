from collections.abc import Callable
from dataclasses import dataclass

from family_tree.domain.enums import InterchangeFormat
from family_tree.domain.identifiers import TreeId
from family_tree.domain.import_vetting import vet_document
from family_tree.domain.interchange import (
    ImportOutcome,
    ImportReport,
    InterchangeDocument,
    ReadingLimits,
    TreeSnapshot,
)
from family_tree.domain.ports import (
    FamilyTreeRepository,
    InterchangeGate,
    InterchangeReader,
    InterchangeWriter,
    ParentLinkRepository,
    PartnershipRepository,
    PersonRepository,
    PhotoStore,
    UnitOfWork,
)
from family_tree.domain.services.importing import DocumentImporter, report_of
from family_tree.domain.services.workspaces import WorkspaceService
from family_tree.domain.workspaces import FamilyTree, Principal


@dataclass(frozen=True, slots=True, kw_only=True)
class InterchangeRepositories:
    trees: FamilyTreeRepository
    people: PersonRepository
    parent_links: ParentLinkRepository
    partnerships: PartnershipRepository
    photos: PhotoStore


class InterchangeService:
    def __init__(
        self,
        *,
        unit_of_work: UnitOfWork,
        workspaces: WorkspaceService,
        gate: InterchangeGate,
        reader: InterchangeReader,
        writer_for: Callable[[InterchangeFormat], InterchangeWriter],
        importer: DocumentImporter,
        repositories: InterchangeRepositories,
    ) -> None:
        self._unit_of_work = unit_of_work
        self._workspaces = workspaces
        self._gate = gate
        self._reader = reader
        self._writer_for = writer_for
        self._importer = importer
        self._repositories = repositories

    def preview(self, principal: Principal, payload: bytes) -> ImportReport:
        self._workspaces.ensure_upload_within_allowance(principal, len(payload))
        limits = self._workspaces.reading_limits_of(principal)
        with self._gate.admit():
            return report_of(self._vetted_document(payload, limits))

    def import_file(self, principal: Principal, payload: bytes) -> ImportOutcome:
        tree = self._workspaces.tree_of(principal)
        self._workspaces.ensure_upload_within_allowance(principal, len(payload))
        limits = self._workspaces.reading_limits_of(principal)
        with self._gate.admit():
            document = self._vetted_document(payload, limits)
            self._workspaces.ensure_document_within_allowance(principal, tree, document)
            return self._imported(principal, tree, document)

    def export(self, principal: Principal, interchange_format: InterchangeFormat) -> bytes:
        writer = self._writer_for(interchange_format)
        return writer.write(self._snapshot(self._workspaces.tree_of(principal).id))

    def _vetted_document(self, payload: bytes, limits: ReadingLimits) -> InterchangeDocument:
        return vet_document(self._reader.read(payload, limits))

    def _imported(
        self, principal: Principal, tree: FamilyTree, document: InterchangeDocument
    ) -> ImportOutcome:
        with self._unit_of_work:
            self._workspaces.lock(tree)
            outcome = self._importer.import_document(tree.id, document)
            if tree.home_person_id is None:
                self._repositories.trees.set_home_person(tree.id, outcome.home_person_id)
            self._workspaces.ensure_within_allowance(principal, tree)
            self._unit_of_work.commit()
        return outcome

    def _snapshot(self, tree_id: TreeId) -> TreeSnapshot:
        return TreeSnapshot(
            people=tuple(self._repositories.people.all(tree_id)),
            parent_links=tuple(self._repositories.parent_links.all(tree_id)),
            partnerships=tuple(self._repositories.partnerships.all(tree_id)),
            photos=self._repositories.photos.all(tree_id),
        )
