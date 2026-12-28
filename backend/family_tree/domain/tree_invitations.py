import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from family_tree.domain.errors import (
    FamilyTreeTooLargeToShare,
    NotFound,
    TreeInvitationExpired,
    TreeInvitationUsed,
    TreeLimitReached,
)
from family_tree.domain.family_trees import FamilyTree
from family_tree.domain.identifiers import MemberId, TreeId, TreeInvitationId
from family_tree.domain.members import Member

TREE_INVITATION_VALIDITY = timedelta(days=7)
TREE_INVITATION_TOKEN_BYTES = 32


@dataclass(frozen=True, slots=True)
class TreeInvitationToken:
    text: str

    def digest(self) -> str:
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True, kw_only=True)
class TreeInvitation:
    id: TreeInvitationId
    tree_id: TreeId
    inviter_id: MemberId
    expires_at: datetime
    accepted_at: datetime | None
    is_expired: bool

    def is_used(self) -> bool:
        return self.accepted_at is not None


@dataclass(frozen=True, slots=True, kw_only=True)
class NewTreeInvitation:
    invitation: TreeInvitation
    token: TreeInvitationToken


@dataclass(frozen=True, slots=True, kw_only=True)
class TreeInvitationPreview:
    tree: FamilyTree
    inviter: Member
    people_count: int
    invitation: TreeInvitation
    is_member: bool
    join_refusal: TreeLimitReached | FamilyTreeTooLargeToShare | None


def generate_tree_invitation_token() -> TreeInvitationToken:
    return TreeInvitationToken(secrets.token_urlsafe(TREE_INVITATION_TOKEN_BYTES))


def ensure_tree_invitation_open(invitation: TreeInvitation) -> None:
    if invitation.is_used():
        raise TreeInvitationUsed(
            "tree_invitation.used", "This invitation link has been used already. Ask for a new one."
        )
    if invitation.is_expired:
        raise TreeInvitationExpired(
            "tree_invitation.expired", "This invitation link has expired. Ask for a new one."
        )


def tree_invitation_not_found() -> NotFound:
    return NotFound("tree_invitation.not_found", "This invitation link is not valid. Ask for a new one.")
