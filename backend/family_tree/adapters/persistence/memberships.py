from collections.abc import Mapping
from itertools import groupby
from operator import itemgetter

from django.db import connections
from django.db.models import QuerySet
from django.db.models.functions import Now

from family_tree.adapters.persistence.changes import change_stamps
from family_tree.adapters.persistence.mappers import SharedTreeOfCreatorMapper, TreeMembershipMapper
from family_tree.adapters.persistence.members import INACTIVE_MEMBER, inactivity_parameters
from family_tree.adapters.persistence.models import TreeMembershipRecord
from family_tree.adapters.persistence.rows import fetch_rows_as_mappings
from family_tree.domain.identifiers import MemberId, PersonId, TreeId
from family_tree.domain.members import InactivityPeriod
from family_tree.domain.memberships import SharedTreeOfCreator, TreeMembership, tree_membership_not_found
from family_tree.domain.read_models import PageQuery, TreeMembershipPage

MEMBERS_BELOW = """
WITH RECURSIVE member_below AS (
    SELECT tree_membership.member_id
    FROM tree_membership
    WHERE tree_membership.tree_id = %(tree_id)s AND tree_membership.inviter_id = %(above_member_id)s
    UNION
    SELECT tree_membership.member_id
    FROM tree_membership
    JOIN member_below ON member_below.member_id = tree_membership.inviter_id
    WHERE tree_membership.tree_id = %(tree_id)s
)
"""
PASSING_INVITEES_UP = """
WITH RECURSIVE leaving_membership AS (
{leaving_memberships}
),
inviter_on_the_way_up AS (
    SELECT tree_membership.tree_id, tree_membership.member_id, leaving_membership.inviter_id
    FROM tree_membership
    JOIN leaving_membership
        ON leaving_membership.tree_id = tree_membership.tree_id
        AND leaving_membership.member_id = tree_membership.inviter_id
    UNION
    SELECT inviter_on_the_way_up.tree_id, inviter_on_the_way_up.member_id, leaving_membership.inviter_id
    FROM inviter_on_the_way_up
    JOIN leaving_membership
        ON leaving_membership.tree_id = inviter_on_the_way_up.tree_id
        AND leaving_membership.member_id = inviter_on_the_way_up.inviter_id
)
UPDATE tree_membership
SET
    inviter_id = inviter_on_the_way_up.inviter_id,
    updated_at = STATEMENT_TIMESTAMP(),
    change_count = tree_membership.change_count + 1
FROM inviter_on_the_way_up
LEFT JOIN leaving_membership AS leaving_inviter
    ON leaving_inviter.tree_id = inviter_on_the_way_up.tree_id
    AND leaving_inviter.member_id = inviter_on_the_way_up.inviter_id
WHERE tree_membership.tree_id = inviter_on_the_way_up.tree_id
    AND tree_membership.member_id = inviter_on_the_way_up.member_id
    AND leaving_inviter.member_id IS NULL
"""
INACTIVE_NON_CREATOR_MEMBERSHIP = f"tree_membership.inviter_id IS NOT NULL AND {INACTIVE_MEMBER}"


class DjangoTreeMembershipRepository:
    def __init__(self, database_alias: str) -> None:
        self._database = database_alias

    def find_membership(self, tree_id: TreeId, member_id: MemberId) -> TreeMembership | None:
        record = self._membership(tree_id, member_id).select_related("member").first()
        return None if record is None else TreeMembershipMapper.to_entity(record)

    def get_membership(self, tree_id: TreeId, member_id: MemberId) -> TreeMembership:
        membership = self.find_membership(tree_id, member_id)
        if membership is None:
            raise tree_membership_not_found()
        return membership

    def find_first_other_membership(self, tree_id: TreeId, member_id: MemberId) -> TreeMembership | None:
        others = self._records().filter(tree_id=tree_id).exclude(member_id=member_id).select_related("member")
        record = others.order_by("created_at", "member_id").first()
        return None if record is None else TreeMembershipMapper.to_entity(record)

    def list_shared_trees_created_by(self, member_id: MemberId) -> list[SharedTreeOfCreator]:
        with connections[self._database].cursor() as cursor:
            cursor.execute(
                """
SELECT family_tree.id, family_tree.name, member.id AS member_id, member.subject, member.full_name
FROM tree_membership AS creator_membership
JOIN family_tree ON family_tree.id = creator_membership.tree_id
JOIN tree_membership
    ON tree_membership.tree_id = creator_membership.tree_id
    AND tree_membership.member_id <> creator_membership.member_id
JOIN member ON member.id = tree_membership.member_id
WHERE creator_membership.member_id = %(member_id)s AND creator_membership.inviter_id IS NULL
ORDER BY family_tree.id, tree_membership.created_at, tree_membership.member_id
""",
                {"member_id": member_id},
            )
            rows = fetch_rows_as_mappings(cursor)
        return [
            SharedTreeOfCreatorMapper.from_rows(list(rows_of_tree))
            for _, rows_of_tree in groupby(rows, key=itemgetter("id"))
        ]

    def list_memberships(
        self, tree_id: TreeId, viewer_member_id: MemberId, query: PageQuery
    ) -> TreeMembershipPage:
        with connections[self._database].cursor() as cursor:
            cursor.execute(
                with_members_below("""{members_below}
SELECT
    tree_membership.tree_id, tree_membership.member_id, tree_membership.inviter_id,
    tree_membership.home_person_id, tree_membership.created_at AS joined_at, member.subject, member.full_name,
    member_below.member_id IS NOT NULL AS can_be_removed
FROM tree_membership
JOIN member ON member.id = tree_membership.member_id
LEFT JOIN member_below ON member_below.member_id = tree_membership.member_id
WHERE tree_membership.tree_id = %(tree_id)s
ORDER BY tree_membership.created_at, tree_membership.member_id
OFFSET %(offset)s LIMIT %(limit)s
"""),
                {
                    "tree_id": tree_id,
                    "above_member_id": viewer_member_id,
                    "offset": query.offset,
                    "limit": query.limit,
                },
            )
            rows = fetch_rows_as_mappings(cursor)
        return TreeMembershipPage(
            total=self._records().filter(tree_id=tree_id).count(),
            memberships=tuple(TreeMembershipMapper.for_viewer_from_row(row) for row in rows),
        )

    def is_below_in_invite_chain(
        self, tree_id: TreeId, member_id: MemberId, above_member_id: MemberId
    ) -> bool:
        with connections[self._database].cursor() as cursor:
            cursor.execute(
                with_members_below("""{members_below}
SELECT count(*) FROM member_below WHERE member_below.member_id = %(member_id)s
"""),
                {"tree_id": tree_id, "member_id": member_id, "above_member_id": above_member_id},
            )
            [(below_count,)] = cursor.fetchall()
        return bool(below_count)

    def count_trees_of(self, member_id: MemberId) -> int:
        return self._records().filter(member_id=member_id).count()

    def count_non_administrators(self, tree_id: TreeId) -> int:
        return self._records().filter(tree_id=tree_id, member__was_seen_as_administrator=False).count()

    def count_other_members(self, tree_id: TreeId, member_id: MemberId) -> int:
        return self._records().filter(tree_id=tree_id).exclude(member_id=member_id).count()

    def find_last_opened_tree_id(self, member_id: MemberId) -> TreeId | None:
        openings = self._records().filter(member_id=member_id, last_opened_at__isnull=False)
        tree_id = openings.order_by("-last_opened_at", "-tree_id").values_list("tree_id", flat=True).first()
        return None if tree_id is None else TreeId(tree_id)

    def add_membership(
        self,
        tree_id: TreeId,
        member_id: MemberId,
        inviter_id: MemberId | None,
        home_person_id: PersonId | None,
    ) -> None:
        self._records().create(
            tree_id=tree_id, member_id=member_id, inviter_id=inviter_id, home_person_id=home_person_id
        )

    def set_home_person(self, tree_id: TreeId, member_id: MemberId, person_id: PersonId | None) -> None:
        self._membership(tree_id, member_id).update(home_person_id=person_id, **change_stamps())

    def set_home_person_if_unset(
        self, tree_id: TreeId, member_id: MemberId, person_id: PersonId | None
    ) -> None:
        unset = self._membership(tree_id, member_id).filter(home_person__isnull=True)
        unset.update(home_person_id=person_id, **change_stamps())

    def record_opening(self, tree_id: TreeId, member_id: MemberId) -> None:
        self._membership(tree_id, member_id).update(last_opened_at=Now(), **change_stamps())

    def pass_invitees_up(self, tree_id: TreeId, member_id: MemberId) -> None:
        pass_invitees_of_leaving_memberships_up(
            self._database,
            """
    SELECT tree_membership.tree_id, tree_membership.member_id, tree_membership.inviter_id
    FROM tree_membership
    WHERE tree_membership.tree_id = %(tree_id)s AND tree_membership.member_id = %(member_id)s
""",
            {"tree_id": tree_id, "member_id": member_id},
        )

    def pass_invitees_of_member_up(self, member_id: MemberId) -> None:
        pass_invitees_of_leaving_memberships_up(
            self._database,
            """
    SELECT tree_membership.tree_id, tree_membership.member_id, tree_membership.inviter_id
    FROM tree_membership
    WHERE tree_membership.member_id = %(member_id)s
""",
            {"member_id": member_id},
        )

    def pass_invitees_of_inactive_members_up(self, period: InactivityPeriod) -> None:
        pass_invitees_of_leaving_memberships_up(
            self._database,
            with_inactive_non_creator_membership("""
    SELECT tree_membership.tree_id, tree_membership.member_id, tree_membership.inviter_id
    FROM tree_membership
    JOIN member ON member.id = tree_membership.member_id
    WHERE {inactive_non_creator_membership}
"""),
            inactivity_parameters(period),
        )

    def pass_other_invitees(self, tree_id: TreeId, from_member_id: MemberId, to_member_id: MemberId) -> None:
        invitees = self._records().filter(tree_id=tree_id, inviter_id=from_member_id)
        invitees.exclude(member_id=to_member_id).update(inviter_id=to_member_id, **change_stamps())

    def make_creator(self, tree_id: TreeId, member_id: MemberId) -> None:
        self._membership(tree_id, member_id).update(inviter_id=None, **change_stamps())

    def delete_membership(self, tree_id: TreeId, member_id: MemberId) -> None:
        self._membership(tree_id, member_id).delete()

    def delete_memberships_of_member(self, member_id: MemberId) -> None:
        self._records().filter(member_id=member_id).delete()

    def delete_memberships_of_inactive_members(self, period: InactivityPeriod) -> None:
        with connections[self._database].cursor() as cursor:
            cursor.execute(
                with_inactive_non_creator_membership("""
DELETE FROM tree_membership
USING member
WHERE member.id = tree_membership.member_id AND {inactive_non_creator_membership}
"""),
                inactivity_parameters(period),
            )

    def _membership(self, tree_id: TreeId, member_id: MemberId) -> QuerySet[TreeMembershipRecord]:
        return self._records().filter(tree_id=tree_id, member_id=member_id)

    def _records(self) -> QuerySet[TreeMembershipRecord]:
        return TreeMembershipRecord.objects.using(self._database)


def with_members_below(statement: str) -> str:
    return statement.format(members_below=MEMBERS_BELOW)


def pass_invitees_of_leaving_memberships_up(
    database_alias: str, leaving_memberships: str, parameters: Mapping[str, int]
) -> None:
    with connections[database_alias].cursor() as cursor:
        cursor.execute(PASSING_INVITEES_UP.format(leaving_memberships=leaving_memberships), parameters)


def with_inactive_non_creator_membership(statement: str) -> str:
    return statement.format(inactive_non_creator_membership=INACTIVE_NON_CREATOR_MEMBERSHIP)
