from collections.abc import Iterator, Mapping, Sequence
from contextlib import AbstractContextManager
from types import TracebackType
from typing import BinaryIO, Protocol, Self

from family_tree.domain.enums import ParentLinkKind, PhotoType, Sex, UsageMeasure
from family_tree.domain.family_trees import FamilyTree, FamilyTreeName, GuestSandbox, Principal
from family_tree.domain.identifiers import (
    MemberId,
    ParentLinkId,
    PartnershipId,
    PersonId,
    TreeId,
    TreeInvitationId,
)
from family_tree.domain.interchange import (
    InterchangeDocument,
    PersonPhoto,
    ReadingLimits,
    TreeRelationships,
)
from family_tree.domain.members import InactivityPeriod, Member, MemberActivity
from family_tree.domain.memberships import SharedTreeOfCreator, TreeMembership
from family_tree.domain.people import Person, PersonProfile
from family_tree.domain.photos import Photo
from family_tree.domain.read_models import (
    ChartScope,
    FamilyChart,
    FamilyTreeSummaryPage,
    PageQuery,
    PeoplePage,
    PeopleQuery,
    PersonSummary,
    TreeGraph,
    TreeInvitationPage,
    TreeMembershipPage,
)
from family_tree.domain.relationships import ParentLink, Partnership, PartnershipTerms
from family_tree.domain.tree_invitations import TreeInvitation


class UnitOfWork(Protocol):
    def __enter__(self) -> Self: ...

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None: ...

    def commit(self) -> None: ...


class FamilyTreeRepository(Protocol):
    def find_tree_of_member(self, tree_id: TreeId, subject: str) -> FamilyTree | None: ...

    def find_sandbox_of(self, session_key: str) -> GuestSandbox | None: ...

    def get(self, tree_id: TreeId) -> FamilyTree: ...

    def add_tree(self, name: FamilyTreeName) -> FamilyTree: ...

    def add_sandbox_tree(self, name: FamilyTreeName, session_key: str) -> FamilyTree: ...

    def rename(self, tree_id: TreeId, name: FamilyTreeName) -> None: ...

    def lock(self, tree_id: TreeId) -> None: ...

    def lock_for_deletion(self, tree_id: TreeId) -> None: ...

    def delete_tree_with_everything_in_it(self, tree_id: TreeId) -> None: ...

    def list_trees_of(self, member_id: MemberId, query: PageQuery) -> FamilyTreeSummaryPage: ...

    def list_sandbox_of(self, session_key: str) -> FamilyTreeSummaryPage: ...

    def set_sandbox_home_person(self, tree_id: TreeId, person_id: PersonId | None) -> None: ...

    def set_sandbox_home_person_if_unset(self, tree_id: TreeId, person_id: PersonId | None) -> None: ...

    def count_sandboxes(self) -> int: ...

    def delete_sandboxes_with_everything_in_them(self) -> None: ...

    def delete_oldest_sandboxes_with_everything_in_them(self, keep: int) -> None: ...

    def lock_trees_of_inactive_members(self, period: InactivityPeriod) -> None: ...

    def delete_abandoned_trees_with_everything_in_them(self, period: InactivityPeriod) -> None: ...

    def lock_trees_of_member(self, member_id: MemberId) -> None: ...

    def delete_trees_whose_only_member_is(self, member_id: MemberId) -> None: ...


class TreeMembershipRepository(Protocol):
    def find_membership(self, tree_id: TreeId, member_id: MemberId) -> TreeMembership | None:
        raise NotImplementedError

    def get_membership(self, tree_id: TreeId, member_id: MemberId) -> TreeMembership:
        raise NotImplementedError

    def find_first_other_membership(self, tree_id: TreeId, member_id: MemberId) -> TreeMembership | None:
        raise NotImplementedError

    def list_shared_trees_created_by(self, member_id: MemberId) -> list[SharedTreeOfCreator]:
        raise NotImplementedError

    def list_memberships(
        self, tree_id: TreeId, viewer_member_id: MemberId, query: PageQuery
    ) -> TreeMembershipPage:
        raise NotImplementedError

    def is_below_in_invite_chain(
        self, tree_id: TreeId, member_id: MemberId, above_member_id: MemberId
    ) -> bool:
        raise NotImplementedError

    def count_trees_of(self, member_id: MemberId) -> int:
        raise NotImplementedError

    def count_non_administrators(self, tree_id: TreeId) -> int:
        raise NotImplementedError

    def count_other_members(self, tree_id: TreeId, member_id: MemberId) -> int:
        raise NotImplementedError

    def find_last_opened_tree_id(self, member_id: MemberId) -> TreeId | None:
        raise NotImplementedError

    def add_membership(
        self,
        tree_id: TreeId,
        member_id: MemberId,
        inviter_id: MemberId | None,
        home_person_id: PersonId | None,
    ) -> None:
        raise NotImplementedError

    def set_home_person(self, tree_id: TreeId, member_id: MemberId, person_id: PersonId | None) -> None:
        raise NotImplementedError

    def set_home_person_if_unset(
        self, tree_id: TreeId, member_id: MemberId, person_id: PersonId | None
    ) -> None:
        raise NotImplementedError

    def record_opening(self, tree_id: TreeId, member_id: MemberId) -> None:
        raise NotImplementedError

    def pass_invitees_up(self, tree_id: TreeId, member_id: MemberId) -> None:
        raise NotImplementedError

    def pass_invitees_of_member_up(self, member_id: MemberId) -> None:
        raise NotImplementedError

    def pass_invitees_of_inactive_members_up(self, period: InactivityPeriod) -> None:
        raise NotImplementedError

    def pass_other_invitees(self, tree_id: TreeId, from_member_id: MemberId, to_member_id: MemberId) -> None:
        raise NotImplementedError

    def make_creator(self, tree_id: TreeId, member_id: MemberId) -> None:
        raise NotImplementedError

    def delete_membership(self, tree_id: TreeId, member_id: MemberId) -> None:
        raise NotImplementedError

    def delete_memberships_of_member(self, member_id: MemberId) -> None:
        raise NotImplementedError

    def delete_memberships_of_inactive_members(self, period: InactivityPeriod) -> None:
        raise NotImplementedError


class TreeInvitationRepository(Protocol):
    def list_open_invitations(
        self, tree_id: TreeId, viewer_member_id: MemberId, query: PageQuery
    ) -> TreeInvitationPage:
        raise NotImplementedError

    def add_invitation(self, tree_id: TreeId, inviter_id: MemberId, token_digest: str) -> TreeInvitation:
        raise NotImplementedError

    def get_by_digest(self, token_digest: str) -> TreeInvitation:
        raise NotImplementedError

    def find_open_invitation(self, tree_id: TreeId, invitation_id: TreeInvitationId) -> TreeInvitation | None:
        raise NotImplementedError

    def delete_invitation(self, invitation_id: TreeInvitationId) -> None:
        raise NotImplementedError

    def delete_invitations_of(self, tree_id: TreeId, member_id: MemberId) -> None:
        raise NotImplementedError

    def delete_invitations_of_member(self, member_id: MemberId) -> None:
        raise NotImplementedError

    def delete_invitations_of_inactive_members(self, period: InactivityPeriod) -> None:
        raise NotImplementedError

    def mark_used(self, invitation_id: TreeInvitationId) -> None:
        raise NotImplementedError


class MemberRepository(Protocol):
    def add_if_missing(self, principal: Principal) -> None:
        raise NotImplementedError

    def get_by_subject(self, subject: str) -> Member:
        raise NotImplementedError

    def find_by_subject(self, subject: str) -> Member | None:
        raise NotImplementedError

    def get(self, member_id: MemberId) -> Member:
        raise NotImplementedError

    def lock(self, member_id: MemberId) -> None:
        raise NotImplementedError

    def record_activity(self, principal: Principal) -> None:
        raise NotImplementedError

    def record_administrator_activity(self, principal: Principal) -> None:
        raise NotImplementedError

    def count_members(self) -> int:
        raise NotImplementedError

    def list_inactive_members(self, period: InactivityPeriod) -> list[MemberActivity]:
        raise NotImplementedError

    def lock_inactive_members(self, period: InactivityPeriod) -> None:
        raise NotImplementedError

    def delete_inactive_members_without_trees(self, period: InactivityPeriod) -> None:
        raise NotImplementedError

    def delete(self, member_id: MemberId) -> None:
        raise NotImplementedError


class FamilyTreeMeter(Protocol):
    def usage(self, tree_id: TreeId, measure: UsageMeasure) -> int: ...


class PersonRepository(Protocol):
    def get(self, tree_id: TreeId, person_id: PersonId) -> Person: ...

    def add(self, tree_id: TreeId, profile: PersonProfile) -> Person: ...

    def add_many(self, tree_id: TreeId, profiles: Sequence[PersonProfile]) -> list[Person]: ...

    def update_unless_changed_meanwhile(self, person: Person) -> None: ...

    def delete(self, tree_id: TreeId, person_id: PersonId) -> None: ...

    def count(self, tree_id: TreeId) -> int: ...

    def search(self, tree_id: TreeId, query: PeopleQuery) -> PeoplePage: ...

    def summaries(self, tree_id: TreeId, person_ids: Sequence[PersonId]) -> list[PersonSummary]: ...

    def first_person_id(self, tree_id: TreeId) -> PersonId | None: ...


class ParentLinkRepository(Protocol):
    def get(self, tree_id: TreeId, link_id: ParentLinkId) -> ParentLink: ...

    def add(
        self, tree_id: TreeId, parent_id: PersonId, child_id: PersonId, kind: ParentLinkKind
    ) -> ParentLink: ...

    def add_many(
        self, tree_id: TreeId, links: Sequence[tuple[PersonId, PersonId, ParentLinkKind]]
    ) -> None: ...

    def change_kind(self, link: ParentLink) -> None: ...

    def delete(self, tree_id: TreeId, link_id: ParentLinkId) -> None: ...

    def parents_of(self, tree_id: TreeId, child_id: PersonId) -> list[ParentLink]: ...

    def children_of(self, tree_id: TreeId, parent_id: PersonId) -> list[ParentLink]: ...


class PartnershipRepository(Protocol):
    def get(self, tree_id: TreeId, partnership_id: PartnershipId) -> Partnership: ...

    def add(
        self, tree_id: TreeId, partner_ids: tuple[PersonId, PersonId], terms: PartnershipTerms
    ) -> Partnership: ...

    def add_many(
        self, tree_id: TreeId, partnerships: Sequence[tuple[PersonId, PersonId, PartnershipTerms]]
    ) -> None: ...

    def update_terms(self, partnership: Partnership) -> None: ...

    def delete(self, tree_id: TreeId, partnership_id: PartnershipId) -> None: ...

    def of_person(self, tree_id: TreeId, person_id: PersonId) -> list[Partnership]: ...


class KinshipGraph(Protocol):
    def is_ancestor(self, tree_id: TreeId, ancestor_id: PersonId, descendant_id: PersonId) -> bool: ...

    def chart(self, tree_id: TreeId, scope: ChartScope) -> FamilyChart: ...

    def whole_tree(self, tree_id: TreeId) -> TreeGraph: ...

    def parent_candidates(self, tree_id: TreeId, child_id: PersonId, text: str) -> list[PersonSummary]: ...

    def child_candidates(self, tree_id: TreeId, parent_id: PersonId, text: str) -> list[PersonSummary]: ...

    def partner_candidates(self, tree_id: TreeId, person_id: PersonId, text: str) -> list[PersonSummary]: ...


class PhotoStore(Protocol):
    def save(self, tree_id: TreeId, person_id: PersonId, photo: Photo) -> None: ...

    def load(self, tree_id: TreeId, person_id: PersonId) -> Photo: ...

    def delete(self, tree_id: TreeId, person_id: PersonId) -> None: ...

    def has_photo(self, tree_id: TreeId, person_id: PersonId) -> bool: ...


class TokenVerifier(Protocol):
    def verify(self, token: str) -> Principal: ...


class InterchangeReader(Protocol):
    def read(self, payload: bytes, limits: ReadingLimits) -> InterchangeDocument: ...


class InterchangeGate(Protocol):
    def admit(self) -> AbstractContextManager[None]: ...


class ExportedTree(Protocol):
    def sex_by_person_id(self) -> Mapping[PersonId, Sex]: ...

    def relationships(self) -> TreeRelationships: ...

    def people_in_id_order(self) -> Iterator[Person]: ...

    def photo_type_by_person_id(self) -> Mapping[PersonId, PhotoType]: ...

    def photos_in_id_order(self) -> Iterator[PersonPhoto]: ...


class ExportedTrees(Protocol):
    def reading(self, tree_id: TreeId) -> AbstractContextManager[ExportedTree]: ...


class InterchangeWriter(Protocol):
    def write(self, tree: ExportedTree) -> BinaryIO: ...


class DemoFamilySource(Protocol):
    def load(self) -> InterchangeDocument: ...
