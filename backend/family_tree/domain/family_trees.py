from dataclasses import dataclass

from family_tree.domain.allowances import (
    ADMINISTRATOR_ALLOWANCE,
    GUEST_ALLOWANCE,
    MEMBER_ALLOWANCE,
    FamilyTreeAllowance,
)
from family_tree.domain.enums import Role
from family_tree.domain.errors import AccessDenied, InvalidInput, MembersOnly, NotFound
from family_tree.domain.identifiers import PersonId, TreeId

MEMBER_ROLES = frozenset({Role.USER, Role.ADMIN})
LONGEST_FAMILY_TREE_NAME = 80
FAMILY_TREE_NAME_INVALID = "A family tree's name has 1 to 80 characters."


@dataclass(frozen=True, slots=True)
class FamilyTreeName:
    text: str

    def __post_init__(self) -> None:
        if not self._is_well_formed():
            raise InvalidInput(
                "family_tree.name_invalid", FAMILY_TREE_NAME_INVALID, {"name": [FAMILY_TREE_NAME_INVALID]}
            )

    def _is_well_formed(self) -> bool:
        return 0 < len(self.text) <= LONGEST_FAMILY_TREE_NAME and self.text == self.text.strip()


@dataclass(frozen=True, slots=True, kw_only=True)
class FamilyTree:
    id: TreeId
    name: FamilyTreeName
    is_sandbox: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class GuestSandbox:
    tree: FamilyTree
    session_key: str
    home_person_id: PersonId | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Principal:
    subject: str
    session_id: str | None
    username: str
    display_name: str
    full_name: str | None
    roles: frozenset[Role]

    def is_member(self) -> bool:
        return bool(self.roles & MEMBER_ROLES)

    def is_guest(self) -> bool:
        return not self.is_member() and Role.GUEST in self.roles

    def is_administrator(self) -> bool:
        return Role.ADMIN in self.roles


@dataclass(frozen=True, slots=True, kw_only=True)
class FamilyTreeOverview:
    tree: FamilyTree
    home_person_id: PersonId | None
    people_count: int
    allowance: FamilyTreeAllowance


SANDBOX_NAME = FamilyTreeName("Rulers of Russia")


def ensure_family_tree_access(principal: Principal) -> None:
    if not principal.is_member() and not principal.is_guest():
        raise AccessDenied("auth.forbidden", "Your account has no access to Family Tree.")


def ensure_has_own_account(principal: Principal) -> None:
    refusal = find_own_account_refusal(principal)
    if refusal is not None:
        raise refusal


def find_own_account_refusal(principal: Principal) -> MembersOnly | None:
    if principal.is_member():
        return None
    return MembersOnly("family_tree.members_only", "Sharing and more family trees need your own account.")


def ensure_has_own_account_to_join(principal: Principal) -> None:
    if not principal.is_member():
        raise MembersOnly(
            "tree_invitation.needs_account", "Sign in with your own account to join a family tree."
        )


def family_tree_not_found() -> NotFound:
    return NotFound(
        "family_tree.not_found", "This family tree does not exist, or you are not one of its members."
    )


def sandbox_key_of(principal: Principal) -> str:
    return principal.session_id or principal.subject


def allowance_of_tree(tree: FamilyTree, non_administrator_count: int) -> FamilyTreeAllowance:
    if tree.is_sandbox:
        return GUEST_ALLOWANCE
    if non_administrator_count == 0:
        return ADMINISTRATOR_ALLOWANCE
    return MEMBER_ALLOWANCE
