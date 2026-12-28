from dataclasses import dataclass
from typing import BinaryIO

from family_tree.domain.dates import GenealogicalDate
from family_tree.domain.enums import Sex
from family_tree.domain.errors import FamilyTreeTooLargeToShare, InvalidInput, MembersOnly, TreeLimitReached
from family_tree.domain.family_trees import FamilyTree
from family_tree.domain.identifiers import MemberId, PersonId, TreeId
from family_tree.domain.members import Member
from family_tree.domain.memberships import TreeMembership
from family_tree.domain.people import Person
from family_tree.domain.relationships import ParentLink, Partnership
from family_tree.domain.tree_invitations import TreeInvitation

MAX_PAGE_SIZE = 100
MAX_PAGE_OFFSET = 1_000_000
MAX_SEARCH_LENGTH = 100
FIRST_MEMBER_NAMES_ON_A_CARD = 3


@dataclass(frozen=True, slots=True, kw_only=True)
class PersonSummary:
    id: PersonId
    given_names: str
    surname: str
    sex: Sex
    birth_date: GenealogicalDate | None
    death_date: GenealogicalDate | None
    is_deceased: bool
    has_photo: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class PeopleQuery:
    text: str
    offset: int
    limit: int

    def __post_init__(self) -> None:
        _require_page_within_bounds(self.offset, self.limit)
        _require_within("search", len(self.text), 0, MAX_SEARCH_LENGTH)


@dataclass(frozen=True, slots=True, kw_only=True)
class PeoplePage:
    total: int
    people: tuple[PersonSummary, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class PageQuery:
    offset: int
    limit: int

    def __post_init__(self) -> None:
        _require_page_within_bounds(self.offset, self.limit)


@dataclass(frozen=True, slots=True, kw_only=True)
class FamilyTreeSummary:
    tree: FamilyTree
    people_count: int
    first_member_full_names: tuple[str | None, ...]
    member_count: int


@dataclass(frozen=True, slots=True, kw_only=True)
class FamilyTreeSummaryPage:
    total: int
    trees: tuple[FamilyTreeSummary, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class FamilyTreeChoice:
    page: FamilyTreeSummaryPage
    last_opened_tree_id: TreeId | None
    start_refusal: MembersOnly | TreeLimitReached | None


@dataclass(frozen=True, slots=True, kw_only=True)
class TreeMembershipForViewer:
    membership: TreeMembership
    can_be_removed: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class TreeMembershipPage:
    total: int
    memberships: tuple[TreeMembershipForViewer, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class TreeMembershipOverview:
    page: TreeMembershipPage
    viewer_member_id: MemberId
    can_leave: bool
    can_hand_over: bool
    can_delete: bool
    invitation_refusal: FamilyTreeTooLargeToShare | None


@dataclass(frozen=True, slots=True, kw_only=True)
class TreeInvitationForViewer:
    invitation: TreeInvitation
    inviter: Member
    can_be_cancelled: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class TreeInvitationPage:
    total: int
    invitations: tuple[TreeInvitationForViewer, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class ParentRelation:
    link: ParentLink
    relative: PersonSummary


@dataclass(frozen=True, slots=True, kw_only=True)
class PartnerRelation:
    partnership: Partnership
    partner: PersonSummary


@dataclass(frozen=True, slots=True, kw_only=True)
class PersonDossier:
    person: Person
    has_photo: bool
    parents: tuple[ParentRelation, ...]
    children: tuple[ParentRelation, ...]
    partnerships: tuple[PartnerRelation, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class ChartScope:
    focus_id: PersonId


@dataclass(frozen=True, slots=True, kw_only=True)
class FamilyChart:
    focus_id: PersonId
    people: tuple[PersonSummary, ...]
    parent_links: tuple[ParentLink, ...]
    partnerships: tuple[Partnership, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class TreeGraph:
    people: tuple[PersonSummary, ...]
    parent_links: tuple[ParentLink, ...]
    partnerships: tuple[Partnership, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class FamilyTreeExport:
    tree: FamilyTree
    file: BinaryIO


def _require_page_within_bounds(offset: int, limit: int) -> None:
    _require_within("offset", offset, 0, MAX_PAGE_OFFSET)
    _require_within("limit", limit, 1, MAX_PAGE_SIZE)


def _require_within(field: str, number: int, lowest: int, highest: int) -> None:
    if not lowest <= number <= highest:
        message = f"Must be between {lowest} and {highest}."
        raise InvalidInput("validation.out_of_range", message, {field: [message]})
