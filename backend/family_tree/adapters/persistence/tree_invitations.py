from typing import Any

from django.db import connections
from django.db.models import QuerySet

from family_tree.adapters.persistence.changes import change_stamps
from family_tree.adapters.persistence.clock import INVITATIONS_OPEN_SINCE, transaction_time
from family_tree.adapters.persistence.mappers import TreeInvitationMapper
from family_tree.adapters.persistence.members import inactivity_parameters
from family_tree.adapters.persistence.memberships import MEMBERS_BELOW, with_inactive_non_creator_membership
from family_tree.adapters.persistence.models import TreeInvitationRecord
from family_tree.adapters.persistence.rows import fetch_rows_as_mappings
from family_tree.domain.identifiers import MemberId, TreeId, TreeInvitationId
from family_tree.domain.members import InactivityPeriod
from family_tree.domain.read_models import PageQuery, TreeInvitationPage
from family_tree.domain.tree_invitations import (
    TREE_INVITATION_VALIDITY,
    TreeInvitation,
    tree_invitation_not_found,
)

TREE_INVITATION_COLUMNS = f"""
    tree_invitation.id, tree_invitation.tree_id, tree_invitation.inviter_id, tree_invitation.accepted_at,
    tree_invitation.created_at + %(tree_invitation_validity)s AS expires_at,
    tree_invitation.created_at <= {INVITATIONS_OPEN_SINCE} AS is_expired"""
OPEN_TREE_INVITATION = (
    f"tree_invitation.accepted_at IS NULL AND tree_invitation.created_at > {INVITATIONS_OPEN_SINCE}"
)


class DjangoTreeInvitationRepository:
    def __init__(self, database_alias: str) -> None:
        self._database = database_alias

    def list_open_invitations(
        self, tree_id: TreeId, viewer_member_id: MemberId, query: PageQuery
    ) -> TreeInvitationPage:
        rows = self._rows(
            """{members_below}
SELECT
    {tree_invitation_columns}, member.subject AS inviter_subject, member.full_name AS inviter_full_name,
    (tree_invitation.inviter_id = %(above_member_id)s OR member_below.member_id IS NOT NULL)
        AS can_be_cancelled
FROM tree_invitation
JOIN member ON member.id = tree_invitation.inviter_id
LEFT JOIN member_below ON member_below.member_id = tree_invitation.inviter_id
WHERE tree_invitation.tree_id = %(tree_id)s AND {open_tree_invitation}
ORDER BY tree_invitation.created_at DESC, tree_invitation.id DESC
OFFSET %(offset)s LIMIT %(limit)s
""",
            {
                "tree_id": tree_id,
                "above_member_id": viewer_member_id,
                "offset": query.offset,
                "limit": query.limit,
            },
        )
        return TreeInvitationPage(
            total=self._count_open_invitations(tree_id),
            invitations=tuple(TreeInvitationMapper.for_viewer_from_row(row) for row in rows),
        )

    def add_invitation(self, tree_id: TreeId, inviter_id: MemberId, token_digest: str) -> TreeInvitation:
        self._records().create(tree_id=tree_id, inviter_id=inviter_id, token_digest=token_digest)
        return self.get_by_digest(token_digest)

    def get_by_digest(self, token_digest: str) -> TreeInvitation:
        rows = self._rows(
            """
SELECT {tree_invitation_columns}
FROM tree_invitation
WHERE tree_invitation.token_digest = %(token_digest)s
""",
            {"token_digest": token_digest},
        )
        if not rows:
            raise tree_invitation_not_found()
        return TreeInvitationMapper.from_row(rows[0])

    def find_open_invitation(self, tree_id: TreeId, invitation_id: TreeInvitationId) -> TreeInvitation | None:
        rows = self._rows(
            """
SELECT {tree_invitation_columns}
FROM tree_invitation
WHERE tree_invitation.tree_id = %(tree_id)s
    AND tree_invitation.id = %(invitation_id)s
    AND {open_tree_invitation}
""",
            {"tree_id": tree_id, "invitation_id": invitation_id},
        )
        return TreeInvitationMapper.from_row(rows[0]) if rows else None

    def delete_invitation(self, invitation_id: TreeInvitationId) -> None:
        self._records().filter(id=invitation_id).delete()

    def delete_invitations_of(self, tree_id: TreeId, member_id: MemberId) -> None:
        self._records().filter(tree_id=tree_id, inviter_id=member_id).delete()

    def delete_invitations_of_member(self, member_id: MemberId) -> None:
        self._records().filter(inviter_id=member_id).delete()

    def delete_invitations_of_inactive_members(self, period: InactivityPeriod) -> None:
        with connections[self._database].cursor() as cursor:
            cursor.execute(
                with_inactive_non_creator_membership("""
DELETE FROM tree_invitation
USING tree_membership
JOIN member ON member.id = tree_membership.member_id
WHERE tree_membership.tree_id = tree_invitation.tree_id
    AND tree_membership.member_id = tree_invitation.inviter_id
    AND {inactive_non_creator_membership}
"""),
                inactivity_parameters(period),
            )

    def mark_used(self, invitation_id: TreeInvitationId) -> None:
        self._records().filter(id=invitation_id).update(accepted_at=transaction_time(), **change_stamps())

    def _rows(self, statement: str, parameters: dict[str, Any]) -> list[dict[str, Any]]:
        with connections[self._database].cursor() as cursor:
            cursor.execute(
                with_tree_invitation_rules(statement),
                parameters | {"tree_invitation_validity": TREE_INVITATION_VALIDITY},
            )
            return fetch_rows_as_mappings(cursor)

    def _count_open_invitations(self, tree_id: TreeId) -> int:
        [row] = self._rows(
            """
SELECT count(*) AS open_invitation_count
FROM tree_invitation
WHERE tree_invitation.tree_id = %(tree_id)s AND {open_tree_invitation}
""",
            {"tree_id": tree_id},
        )
        open_invitation_count: int = row["open_invitation_count"]
        return open_invitation_count

    def _records(self) -> QuerySet[TreeInvitationRecord]:
        return TreeInvitationRecord.objects.using(self._database)


def with_tree_invitation_rules(statement: str) -> str:
    return statement.format(
        members_below=MEMBERS_BELOW,
        tree_invitation_columns=TREE_INVITATION_COLUMNS,
        open_tree_invitation=OPEN_TREE_INVITATION,
    )
