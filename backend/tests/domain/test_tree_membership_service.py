from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any
from unittest.mock import call, create_autospec

import pytest

from family_tree.domain.family_trees import FamilyTree, FamilyTreeName
from family_tree.domain.identifiers import MemberId, TreeId
from family_tree.domain.members import InactivityPeriod, Member
from family_tree.domain.memberships import HandOverPicksNeeded, SharedTreeOfCreator
from family_tree.domain.ports import (
    FamilyTreeMeter,
    FamilyTreeRepository,
    MemberRepository,
    PersonRepository,
    TreeInvitationRepository,
    TreeMembershipRepository,
)
from family_tree.domain.services.family_trees import FamilyTreeService
from family_tree.domain.services.memberships import TreeMembershipService
from tests.domain.journals import JournaledUnitOfWork, journaled

MONTH = InactivityPeriod(30)
ALBERT_ID = MemberId(3)
LENA_ID = MemberId(8)
SHARED_TREE = SharedTreeOfCreator(
    tree=FamilyTree(id=TreeId(7), name=FamilyTreeName("Семья Лены"), is_sandbox=False),
    other_members=(Member(id=LENA_ID, subject="subject-lena", full_name="Lena Jovanović"),),
)
CLEANUP_STEPS = (
    "lock_inactive_members",
    "lock_trees_of_inactive_members",
    "delete_abandoned_trees_with_everything_in_them",
    "pass_invitees_of_inactive_members_up",
    "delete_invitations_of_inactive_members",
    "delete_memberships_of_inactive_members",
    "delete_inactive_members_without_trees",
)
ACCOUNT_LOCKS = ("lock", "lock_trees_of_member", "list_shared_trees_created_by")
HAND_OVER_STEPS = ("pass_other_invitees", "delete_invitations_of", "delete_membership", "make_creator")
ACCOUNT_REMOVAL_STEPS = (
    "delete_trees_whose_only_member_is",
    "pass_invitees_of_member_up",
    "delete_invitations_of_member",
    "delete_memberships_of_member",
    "delete",
)

TREE_STEPS = (
    "lock_trees_of_inactive_members",
    "delete_abandoned_trees_with_everything_in_them",
    "lock_trees_of_member",
    "delete_trees_whose_only_member_is",
)
MEMBERSHIP_STEPS = (
    "pass_other_invitees",
    "delete_membership",
    "make_creator",
    "pass_invitees_of_inactive_members_up",
    "delete_memberships_of_inactive_members",
    "pass_invitees_of_member_up",
    "delete_memberships_of_member",
)
MEMBER_STEPS = ("lock_inactive_members", "delete_inactive_members_without_trees", "lock", "delete")
INVITATION_STEPS = (
    "delete_invitations_of",
    "delete_invitations_of_inactive_members",
    "delete_invitations_of_member",
)


@dataclass(frozen=True, slots=True, kw_only=True)
class JournaledPorts:
    trees: Any
    memberships: Any
    members: Any
    invitations: Any


def test_inactive_members_are_cleaned_up_in_one_unit_of_work_members_first_then_their_trees() -> None:
    journal: list[str] = []
    ports = journaled_ports(journal, [])
    service_with(journal, ports).remove_inactive_members_and_abandoned_trees(MONTH)
    assert journal == ["begin", *CLEANUP_STEPS, "commit", "end"]
    assert [
        *ports.members.method_calls,
        *ports.trees.method_calls,
        *ports.memberships.method_calls,
        *ports.invitations.method_calls,
    ] == [
        call.lock_inactive_members(MONTH),
        call.delete_inactive_members_without_trees(MONTH),
        call.lock_trees_of_inactive_members(MONTH),
        call.delete_abandoned_trees_with_everything_in_them(MONTH),
        call.pass_invitees_of_inactive_members_up(MONTH),
        call.delete_memberships_of_inactive_members(MONTH),
        call.delete_invitations_of_inactive_members(MONTH),
    ]


def test_an_account_is_removed_in_one_unit_of_work_member_first_then_its_trees_then_each_hand_over() -> None:
    journal: list[str] = []
    ports = journaled_ports(journal, [SHARED_TREE])
    service_with(journal, ports).remove_member_account(ALBERT_ID, {SHARED_TREE.tree.id: LENA_ID})
    assert journal == ["begin", *ACCOUNT_LOCKS, *HAND_OVER_STEPS, *ACCOUNT_REMOVAL_STEPS, "commit", "end"]
    assert ports.memberships.make_creator.call_args_list == [call(SHARED_TREE.tree.id, LENA_ID)]


def test_a_missing_pick_refuses_the_account_removal_before_anything_is_written() -> None:
    journal: list[str] = []
    with pytest.raises(HandOverPicksNeeded) as raised:
        service_with(journal, journaled_ports(journal, [SHARED_TREE])).remove_member_account(ALBERT_ID, {})
    assert (journal, raised.value.shared_trees) == (["begin", *ACCOUNT_LOCKS, "end"], (SHARED_TREE,))


def journaled_ports(journal: list[str], shared_trees: Sequence[SharedTreeOfCreator]) -> JournaledPorts:
    memberships = journaled(TreeMembershipRepository, journal, *MEMBERSHIP_STEPS)
    memberships.list_shared_trees_created_by.side_effect = shared_trees_listed_in(journal, shared_trees)
    return JournaledPorts(
        trees=journaled(FamilyTreeRepository, journal, *TREE_STEPS),
        memberships=memberships,
        members=journaled(MemberRepository, journal, *MEMBER_STEPS),
        invitations=journaled(TreeInvitationRepository, journal, *INVITATION_STEPS),
    )


def service_with(journal: list[str], ports: JournaledPorts) -> TreeMembershipService:
    return TreeMembershipService(
        unit_of_work=JournaledUnitOfWork(journal),
        family_tree_service=FamilyTreeService(
            unit_of_work=JournaledUnitOfWork(journal),
            trees=ports.trees,
            memberships=ports.memberships,
            members=ports.members,
            people=create_autospec(PersonRepository, instance=True),
            meter=create_autospec(FamilyTreeMeter, instance=True),
        ),
        trees=ports.trees,
        memberships=ports.memberships,
        members=ports.members,
        invitations=ports.invitations,
    )


def shared_trees_listed_in(
    journal: list[str], shared_trees: Sequence[SharedTreeOfCreator]
) -> Callable[[MemberId], list[SharedTreeOfCreator]]:
    def list_shared_trees_created_by(_member_id: MemberId) -> list[SharedTreeOfCreator]:
        journal.append("list_shared_trees_created_by")
        return list(shared_trees)

    return list_shared_trees_created_by
