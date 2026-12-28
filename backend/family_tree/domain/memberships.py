from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from family_tree.domain.errors import (
    AccessDenied,
    CreatorMustHandOver,
    DomainError,
    FamilyTreeHasOtherMembers,
    MembersOnly,
    NotFound,
    RuleViolation,
    TreeLimitReached,
)
from family_tree.domain.family_trees import FamilyTree, Principal, find_own_account_refusal
from family_tree.domain.identifiers import MemberId, PersonId, TreeId
from family_tree.domain.members import Member

MAX_TREES_PER_MEMBER = 5


@dataclass(frozen=True, slots=True, kw_only=True)
class TreeMembership:
    tree_id: TreeId
    member: Member
    inviter_id: MemberId | None
    home_person_id: PersonId | None
    joined_at: datetime

    def is_creator(self) -> bool:
        return self.inviter_id is None


@dataclass(frozen=True, slots=True, kw_only=True)
class SharedTreeOfCreator:
    tree: FamilyTree
    other_members: tuple[Member, ...]

    def has_other_member(self, member_id: MemberId) -> bool:
        return any(member.id == member_id for member in self.other_members)


class HandOverPicksNeeded(DomainError):
    def __init__(self, code: str, message: str, shared_trees: Sequence[SharedTreeOfCreator]) -> None:
        super().__init__(code, message)
        self.shared_trees = tuple(shared_trees)


def find_start_refusal(principal: Principal, tree_count: int) -> MembersOnly | TreeLimitReached | None:
    own_account_refusal = find_own_account_refusal(principal)
    if own_account_refusal is not None:
        return own_account_refusal
    return find_start_limit_refusal(principal, tree_count)


def find_start_limit_refusal(principal: Principal, tree_count: int) -> TreeLimitReached | None:
    if _can_be_in_one_more_family_tree(principal, tree_count):
        return None
    return TreeLimitReached("family_tree.start_limit_reached", "Leave one family tree to start a new one.")


def find_join_limit_refusal(principal: Principal, tree_count: int) -> TreeLimitReached | None:
    if _can_be_in_one_more_family_tree(principal, tree_count):
        return None
    return TreeLimitReached("family_tree.join_limit_reached", "Leave one family tree to join a new one.")


def find_deletion_refusal(
    membership: TreeMembership, other_member_count: int
) -> FamilyTreeHasOtherMembers | None:
    if membership.is_creator() and other_member_count == 0:
        return None
    return FamilyTreeHasOtherMembers(
        "family_tree.has_other_members",
        "Other members are in this family tree; remove them before you delete it.",
    )


def find_leaving_refusal(membership: TreeMembership) -> CreatorMustHandOver | None:
    if not membership.is_creator():
        return None
    return CreatorMustHandOver(
        "tree_membership.creator_must_hand_over",
        "You are this family tree's creator; hand it to another member before you leave.",
    )


def find_hand_over_refusal(
    handing_member: TreeMembership, new_creator: TreeMembership | None
) -> AccessDenied | NotFound | RuleViolation | None:
    if not handing_member.is_creator():
        return AccessDenied(
            "tree_membership.creator_only", "Only this family tree's creator can hand it over."
        )
    if new_creator is None:
        return tree_membership_not_found()
    if new_creator.member.id == handing_member.member.id:
        return RuleViolation(
            "tree_membership.self_hand_over", "Pick another member to take this family tree over."
        )
    return None


def find_hand_over_pick_refusal(
    shared_trees: Sequence[SharedTreeOfCreator], new_creator_id_by_tree_id: Mapping[TreeId, MemberId]
) -> HandOverPicksNeeded | None:
    if _is_another_member_picked_for_exactly_the_shared_trees(shared_trees, new_creator_id_by_tree_id):
        return None
    return HandOverPicksNeeded(
        "tree_membership.hand_over_picks_needed",
        "Name the member who takes over each shared family tree this member started.",
        shared_trees,
    )


def tree_membership_not_found() -> NotFound:
    return NotFound("tree_membership.not_found", "This person is not a member of this family tree.")


def _can_be_in_one_more_family_tree(principal: Principal, tree_count: int) -> bool:
    return principal.is_administrator() or tree_count < MAX_TREES_PER_MEMBER


def _is_another_member_picked_for_exactly_the_shared_trees(
    shared_trees: Sequence[SharedTreeOfCreator], new_creator_id_by_tree_id: Mapping[TreeId, MemberId]
) -> bool:
    if set(new_creator_id_by_tree_id) != {shared_tree.tree.id for shared_tree in shared_trees}:
        return False
    return all(
        shared_tree.has_other_member(new_creator_id_by_tree_id[shared_tree.tree.id])
        for shared_tree in shared_trees
    )
