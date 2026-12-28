from dataclasses import dataclass

from family_tree.domain.allowances import ADMINISTRATOR_ALLOWANCE, ALLOWANCES, FamilyTreeAllowance
from family_tree.domain.enums import OwnerKind, Role
from family_tree.domain.errors import AccessDenied
from family_tree.domain.identifiers import PersonId, TreeId

MEMBER_ROLES = frozenset({Role.USER, Role.ADMIN})


@dataclass(frozen=True, slots=True)
class FamilyTreeOwner:
    kind: OwnerKind
    key: str


@dataclass(frozen=True, slots=True, kw_only=True)
class FamilyTree:
    id: TreeId
    owner: FamilyTreeOwner
    home_person_id: PersonId | None

    def is_sandbox(self) -> bool:
        return self.owner.kind is OwnerKind.GUEST


@dataclass(frozen=True, slots=True, kw_only=True)
class Principal:
    subject: str
    session_id: str | None
    username: str
    display_name: str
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
    people_count: int
    allowance: FamilyTreeAllowance


def family_tree_owner_of(principal: Principal) -> FamilyTreeOwner:
    if principal.is_member():
        return FamilyTreeOwner(OwnerKind.MEMBER, principal.subject)
    if principal.is_guest():
        return FamilyTreeOwner(OwnerKind.GUEST, principal.session_id or principal.subject)
    raise AccessDenied("auth.forbidden", "Your account has no access to Family Tree.")


def allowance_of(principal: Principal) -> FamilyTreeAllowance:
    if principal.is_administrator():
        return ADMINISTRATOR_ALLOWANCE
    return ALLOWANCES[family_tree_owner_of(principal).kind]
