from datetime import UTC, datetime

import pytest

from family_tree.domain.enums import Role
from family_tree.domain.family_trees import FamilyTree, FamilyTreeName, Principal
from family_tree.domain.identifiers import MemberId, PersonId, TreeId
from family_tree.domain.members import Member
from family_tree.domain.memberships import (
    SharedTreeOfCreator,
    TreeMembership,
    find_deletion_refusal,
    find_hand_over_pick_refusal,
    find_hand_over_refusal,
    find_join_limit_refusal,
    find_leaving_refusal,
    find_start_refusal,
)

CREATOR_ID = MemberId(3)
JOINER_ID = MemberId(8)
LENAS_TREE_ID = TreeId(21)
PETARS_TREE_ID = TreeId(22)
LENA_ID = MemberId(14)
MARKO_ID = MemberId(15)
PETAR_ID = MemberId(16)
SHARED_TREES = (
    SharedTreeOfCreator(
        tree=FamilyTree(id=LENAS_TREE_ID, name=FamilyTreeName("Семья Лены"), is_sandbox=False),
        other_members=(
            Member(id=LENA_ID, subject="subject-lena", full_name="Lena Jovanović"),
            Member(id=MARKO_ID, subject="subject-marko", full_name="Marko Jovanović"),
        ),
    ),
    SharedTreeOfCreator(
        tree=FamilyTree(id=PETARS_TREE_ID, name=FamilyTreeName("Petar's family"), is_sandbox=False),
        other_members=(Member(id=PETAR_ID, subject="subject-petar", full_name=None),),
    ),
)
PICKS_NEEDED = "tree_membership.hand_over_picks_needed"


def principal(roles: frozenset[Role]) -> Principal:
    return Principal(
        subject="subject-1",
        session_id="session-1",
        username="user",
        display_name="User",
        full_name="Ada Lovelace",
        roles=roles,
    )


def membership(inviter_id: MemberId | None, member_id: MemberId = JOINER_ID) -> TreeMembership:
    return TreeMembership(
        tree_id=TreeId(7),
        member=Member(id=member_id, subject=f"subject-{member_id}", full_name="Lena Jovanović"),
        inviter_id=inviter_id,
        home_person_id=PersonId(12),
        joined_at=datetime(2027, 1, 5, 18, 0, tzinfo=UTC),
    )


@pytest.mark.parametrize(
    ("roles", "tree_count", "refusal_code"),
    [
        pytest.param(frozenset({Role.USER}), 0, None, id="a member in no family tree"),
        pytest.param(frozenset({Role.USER}), 4, None, id="a member in 4 family trees"),
        pytest.param(
            frozenset({Role.USER}), 5, "family_tree.start_limit_reached", id="a member in 5 family trees"
        ),
        pytest.param(frozenset({Role.USER, Role.ADMIN}), 5, None, id="an administrator in 5 family trees"),
        pytest.param(frozenset({Role.ADMIN}), 9, None, id="an administrator in 9 family trees"),
        pytest.param(frozenset({Role.GUEST}), 0, "family_tree.members_only", id="a guest"),
    ],
)
def test_a_member_may_start_a_family_tree_while_in_fewer_than_5_unless_an_administrator(
    roles: frozenset[Role], tree_count: int, refusal_code: str | None
) -> None:
    refusal = find_start_refusal(principal(roles), tree_count)
    assert (None if refusal is None else refusal.code) == refusal_code


@pytest.mark.parametrize(
    ("inviter_id", "other_member_count", "refusal_code"),
    [
        pytest.param(None, 0, None, id="its creator alone"),
        pytest.param(None, 1, "family_tree.has_other_members", id="its creator with one other member"),
        pytest.param(None, 4, "family_tree.has_other_members", id="its creator with four other members"),
        pytest.param(CREATOR_ID, 0, "family_tree.has_other_members", id="a member who joined it, alone"),
        pytest.param(CREATOR_ID, 1, "family_tree.has_other_members", id="a member who joined it"),
    ],
)
def test_a_family_tree_may_be_deleted_only_by_its_creator_alone_in_it(
    inviter_id: MemberId | None, other_member_count: int, refusal_code: str | None
) -> None:
    refusal = find_deletion_refusal(membership(inviter_id), other_member_count)
    assert (None if refusal is None else refusal.code) == refusal_code


@pytest.mark.parametrize(
    ("roles", "tree_count", "refusal_code"),
    [
        pytest.param(frozenset({Role.USER}), 0, None, id="a member in no family tree"),
        pytest.param(frozenset({Role.USER}), 4, None, id="a member in 4 family trees"),
        pytest.param(
            frozenset({Role.USER}), 5, "family_tree.join_limit_reached", id="a member in 5 family trees"
        ),
        pytest.param(frozenset({Role.USER, Role.ADMIN}), 5, None, id="an administrator in 5 family trees"),
    ],
)
def test_a_member_may_join_a_family_tree_while_in_fewer_than_5_unless_an_administrator(
    roles: frozenset[Role], tree_count: int, refusal_code: str | None
) -> None:
    refusal = find_join_limit_refusal(principal(roles), tree_count)
    assert (None if refusal is None else refusal.code) == refusal_code


@pytest.mark.parametrize(
    ("inviter_id", "refusal_code"),
    [
        pytest.param(None, "tree_membership.creator_must_hand_over", id="the creator"),
        pytest.param(CREATOR_ID, None, id="a member who joined"),
    ],
)
def test_only_a_member_who_joined_may_leave_without_handing_the_tree_over(
    inviter_id: MemberId | None, refusal_code: str | None
) -> None:
    refusal = find_leaving_refusal(membership(inviter_id))
    assert (None if refusal is None else refusal.code) == refusal_code


@pytest.mark.parametrize(
    ("handing_member", "new_creator", "refusal_code"),
    [
        pytest.param(
            membership(None, CREATOR_ID), membership(CREATOR_ID), None, id="the creator to another member"
        ),
        pytest.param(
            membership(CREATOR_ID),
            membership(CREATOR_ID, MemberId(9)),
            "tree_membership.creator_only",
            id="a member",
        ),
        pytest.param(
            membership(None, CREATOR_ID),
            membership(None, CREATOR_ID),
            "tree_membership.self_hand_over",
            id="the creator to himself",
        ),
        pytest.param(
            membership(None, CREATOR_ID), None, "tree_membership.not_found", id="the creator to nobody"
        ),
    ],
)
def test_only_the_creator_hands_the_tree_over_and_only_to_another_member(
    handing_member: TreeMembership, new_creator: TreeMembership | None, refusal_code: str | None
) -> None:
    refusal = find_hand_over_refusal(handing_member, new_creator)
    assert (None if refusal is None else refusal.code) == refusal_code


@pytest.mark.parametrize(
    ("new_creator_id_by_tree_id", "refusal_code"),
    [
        pytest.param({LENAS_TREE_ID: LENA_ID, PETARS_TREE_ID: PETAR_ID}, None, id="another member of each"),
        pytest.param(
            {LENAS_TREE_ID: MARKO_ID, PETARS_TREE_ID: PETAR_ID}, None, id="the later of two members"
        ),
        pytest.param({LENAS_TREE_ID: LENA_ID}, PICKS_NEEDED, id="a shared tree without a pick"),
        pytest.param({}, PICKS_NEEDED, id="no pick at all"),
        pytest.param(
            {LENAS_TREE_ID: PETAR_ID, PETARS_TREE_ID: PETAR_ID}, PICKS_NEEDED, id="a member of another tree"
        ),
        pytest.param(
            {LENAS_TREE_ID: CREATOR_ID, PETARS_TREE_ID: PETAR_ID}, PICKS_NEEDED, id="the account itself"
        ),
        pytest.param(
            {LENAS_TREE_ID: LENA_ID, PETARS_TREE_ID: PETAR_ID, TreeId(23): LENA_ID},
            PICKS_NEEDED,
            id="a pick for a tree the account did not start",
        ),
    ],
)
def test_each_shared_tree_the_account_started_needs_another_of_its_members_and_no_other_tree_a_pick(
    new_creator_id_by_tree_id: dict[TreeId, MemberId], refusal_code: str | None
) -> None:
    refusal = find_hand_over_pick_refusal(SHARED_TREES, new_creator_id_by_tree_id)
    assert (None if refusal is None else refusal.code) == refusal_code


@pytest.mark.parametrize(
    ("new_creator_id_by_tree_id", "refusal_code"),
    [
        pytest.param({}, None, id="no pick"),
        pytest.param({LENAS_TREE_ID: LENA_ID}, PICKS_NEEDED, id="a pick"),
    ],
)
def test_an_account_that_started_no_shared_tree_takes_no_pick(
    new_creator_id_by_tree_id: dict[TreeId, MemberId], refusal_code: str | None
) -> None:
    refusal = find_hand_over_pick_refusal((), new_creator_id_by_tree_id)
    assert (None if refusal is None else refusal.code) == refusal_code


def test_the_pick_refusal_names_every_shared_tree_the_account_started_with_its_other_members() -> None:
    refusal = find_hand_over_pick_refusal(SHARED_TREES, {LENAS_TREE_ID: LENA_ID})
    assert refusal is not None
    assert (refusal.message, refusal.shared_trees) == (
        "Name the member who takes over each shared family tree this member started.",
        SHARED_TREES,
    )
