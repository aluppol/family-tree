import pytest

from family_tree.domain.allowances import (
    ADMINISTRATOR_ALLOWANCE,
    GUEST_ALLOWANCE,
    MEMBER_ALLOWANCE,
    FamilyTreeAllowance,
)
from family_tree.domain.enums import Role
from family_tree.domain.errors import AccessDenied, InvalidInput
from family_tree.domain.family_trees import (
    FamilyTree,
    FamilyTreeName,
    Principal,
    allowance_of_tree,
    ensure_family_tree_access,
    sandbox_key_of,
)
from family_tree.domain.identifiers import TreeId

SANDBOX = FamilyTree(id=TreeId(3), name=FamilyTreeName("Rulers of Russia"), is_sandbox=True)
SHARED_TREE = FamilyTree(id=TreeId(7), name=FamilyTreeName("Семья Лены"), is_sandbox=False)


def principal(roles: frozenset[Role], session_id: str | None = "session-1") -> Principal:
    return Principal(
        subject="subject-1",
        session_id=session_id,
        username="user",
        display_name="User",
        full_name="Ada Lovelace",
        roles=roles,
    )


@pytest.mark.parametrize(("session_id", "sandbox_key"), [("session-1", "session-1"), (None, "subject-1")])
def test_a_sandbox_is_found_by_the_session_else_by_the_subject(
    session_id: str | None, sandbox_key: str
) -> None:
    assert sandbox_key_of(principal(frozenset({Role.GUEST}), session_id)) == sandbox_key


@pytest.mark.parametrize(
    "roles",
    [
        frozenset({Role.USER}),
        frozenset({Role.ADMIN}),
        frozenset({Role.USER, Role.GUEST}),
        frozenset({Role.GUEST}),
    ],
)
def test_each_role_has_access_to_family_tree(roles: frozenset[Role]) -> None:
    ensure_family_tree_access(principal(roles))


def test_a_principal_without_a_role_has_no_access_to_family_tree() -> None:
    with pytest.raises(AccessDenied) as raised:
        ensure_family_tree_access(principal(frozenset()))
    assert raised.value.code == "auth.forbidden"


@pytest.mark.parametrize("text", ["Семья Лены", "Family tree", "a", "x" * 80])
def test_a_family_tree_name_of_1_to_80_characters_is_kept_as_given(text: str) -> None:
    assert FamilyTreeName(text).text == text


@pytest.mark.parametrize("text", ["", "   ", " Семья Лены", "Семья Лены ", "x" * 81])
def test_a_blank_padded_or_too_long_family_tree_name_is_refused(text: str) -> None:
    with pytest.raises(InvalidInput) as raised:
        FamilyTreeName(text)
    assert (raised.value.code, raised.value.message, dict(raised.value.fields)) == (
        "family_tree.name_invalid",
        "A family tree's name has 1 to 80 characters.",
        {"name": ["A family tree's name has 1 to 80 characters."]},
    )


@pytest.mark.parametrize(
    ("tree", "non_administrator_count", "allowance"),
    [
        pytest.param(SANDBOX, 0, GUEST_ALLOWANCE, id="a sandbox"),
        pytest.param(SHARED_TREE, 0, ADMINISTRATOR_ALLOWANCE, id="every member has the administrator mark"),
        pytest.param(SHARED_TREE, 1, MEMBER_ALLOWANCE, id="one member without the mark"),
        pytest.param(SHARED_TREE, 4, MEMBER_ALLOWANCE, id="several members without the mark"),
    ],
)
def test_a_family_tree_is_held_to_the_allowance_its_members_give_it(
    tree: FamilyTree, non_administrator_count: int, allowance: FamilyTreeAllowance
) -> None:
    assert allowance_of_tree(tree, non_administrator_count) is allowance


@pytest.mark.parametrize(
    ("roles", "is_administrator"),
    [
        (frozenset({Role.ADMIN}), True),
        (frozenset({Role.USER, Role.ADMIN}), True),
        (frozenset({Role.USER}), False),
        (frozenset({Role.GUEST}), False),
    ],
)
def test_only_the_admin_role_makes_an_administrator(roles: frozenset[Role], is_administrator: bool) -> None:
    assert principal(roles).is_administrator() is is_administrator
