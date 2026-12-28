from collections.abc import Mapping
from typing import Any

from django.db import IntegrityError, connections, transaction
from django.db.backends.utils import CursorWrapper
from django.db.models import QuerySet

from family_tree.adapters.persistence.changes import change_stamps
from family_tree.adapters.persistence.mappers import (
    FamilyTreeMapper,
    FamilyTreeSummaryMapper,
    GuestSandboxMapper,
)
from family_tree.adapters.persistence.members import inactivity_parameters, with_inactive_member
from family_tree.adapters.persistence.models import FamilyTreeRecord, GuestSandboxRecord, TreeMembershipRecord
from family_tree.adapters.persistence.rows import fetch_rows_as_mappings
from family_tree.domain.errors import SandboxAlreadyExists
from family_tree.domain.family_trees import FamilyTree, FamilyTreeName, GuestSandbox, family_tree_not_found
from family_tree.domain.identifiers import MemberId, PersonId, TreeId
from family_tree.domain.members import InactivityPeriod
from family_tree.domain.read_models import FIRST_MEMBER_NAMES_ON_A_CARD, FamilyTreeSummaryPage, PageQuery


class DjangoFamilyTreeRepository:
    def __init__(self, database_alias: str) -> None:
        self._database = database_alias

    def find_tree_of_member(self, tree_id: TreeId, subject: str) -> FamilyTree | None:
        memberships = self._memberships().select_related("tree")
        membership = memberships.filter(tree_id=tree_id, member__subject=subject).first()
        return None if membership is None else FamilyTreeMapper.to_member_tree(membership.tree)

    def find_sandbox_of(self, session_key: str) -> GuestSandbox | None:
        sandbox = self._sandboxes().select_related("tree").filter(session_key=session_key).first()
        return None if sandbox is None else GuestSandboxMapper.to_entity(sandbox)

    def get(self, tree_id: TreeId) -> FamilyTree:
        with connections[self._database].cursor() as cursor:
            cursor.execute(
                """
SELECT family_tree.id, family_tree.name, guest_sandbox.tree_id IS NOT NULL AS is_sandbox
FROM family_tree
LEFT JOIN guest_sandbox ON guest_sandbox.tree_id = family_tree.id
WHERE family_tree.id = %(tree_id)s
""",
                {"tree_id": tree_id},
            )
            rows = fetch_rows_as_mappings(cursor)
        if not rows:
            raise family_tree_not_found()
        return FamilyTreeMapper.from_row(rows[0])

    def add_tree(self, name: FamilyTreeName) -> FamilyTree:
        return FamilyTreeMapper.to_member_tree(self._records().create(name=name.text))

    def add_sandbox_tree(self, name: FamilyTreeName, session_key: str) -> FamilyTree:
        try:
            with transaction.atomic(using=self._database):
                record = self._records().create(name=name.text)
                self._sandboxes().create(tree=record, session_key=session_key)
        except IntegrityError as error:
            raise SandboxAlreadyExists("sandbox.exists", "This sandbox already exists.") from error
        return FamilyTreeMapper.to_sandbox_tree(record)

    def rename(self, tree_id: TreeId, name: FamilyTreeName) -> None:
        self._records().filter(id=tree_id).update(name=name.text, **change_stamps())

    def lock(self, tree_id: TreeId) -> None:
        if not self._records().select_for_update(no_key=True).filter(id=tree_id).exists():
            raise family_tree_not_found()

    def lock_for_deletion(self, tree_id: TreeId) -> None:
        if not self._records().select_for_update().filter(id=tree_id).exists():
            raise family_tree_not_found()

    def delete_tree_with_everything_in_it(self, tree_id: TreeId) -> None:
        delete_locked_trees_with_everything_in_them(
            self._database,
            """
SELECT family_tree.id
FROM family_tree
WHERE family_tree.id = %(tree_id)s
""",
            {"tree_id": tree_id},
        )

    def list_trees_of(self, member_id: MemberId, query: PageQuery) -> FamilyTreeSummaryPage:
        rows = self._summary_rows_of_tree_page(
            {
                "member_id": member_id,
                "offset": query.offset,
                "limit": query.limit,
                "names_on_a_card": FIRST_MEMBER_NAMES_ON_A_CARD,
            }
        )
        return FamilyTreeSummaryPage(
            total=self._memberships().filter(member_id=member_id).count(),
            trees=tuple(FamilyTreeSummaryMapper.member_tree_from_row(row) for row in rows),
        )

    def list_sandbox_of(self, session_key: str) -> FamilyTreeSummaryPage:
        with connections[self._database].cursor() as cursor:
            cursor.execute(
                """
SELECT family_tree.id, family_tree.name, count(person.id) AS people_count
FROM guest_sandbox
JOIN family_tree ON family_tree.id = guest_sandbox.tree_id
LEFT JOIN person ON person.tree_id = family_tree.id
WHERE guest_sandbox.session_key = %(session_key)s
GROUP BY family_tree.id, family_tree.name
""",
                {"session_key": session_key},
            )
            sandboxes = tuple(
                FamilyTreeSummaryMapper.sandbox_from_row(row) for row in fetch_rows_as_mappings(cursor)
            )
        return FamilyTreeSummaryPage(total=len(sandboxes), trees=sandboxes)

    def set_sandbox_home_person(self, tree_id: TreeId, person_id: PersonId | None) -> None:
        self._sandboxes().filter(tree_id=tree_id).update(home_person_id=person_id, **change_stamps())

    def set_sandbox_home_person_if_unset(self, tree_id: TreeId, person_id: PersonId | None) -> None:
        unset = self._sandboxes().filter(tree_id=tree_id, home_person__isnull=True)
        unset.update(home_person_id=person_id, **change_stamps())

    def count_sandboxes(self) -> int:
        return self._sandboxes().count()

    def delete_sandboxes_with_everything_in_them(self) -> None:
        delete_locked_trees_with_everything_in_them(
            self._database,
            """
SELECT family_tree.id
FROM family_tree
JOIN guest_sandbox ON guest_sandbox.tree_id = family_tree.id
ORDER BY family_tree.id
FOR UPDATE OF family_tree
""",
            {},
        )

    def delete_oldest_sandboxes_with_everything_in_them(self, keep: int) -> None:
        delete_locked_trees_with_everything_in_them(
            self._database,
            """
WITH stale_sandbox AS (
    SELECT guest_sandbox.tree_id
    FROM guest_sandbox
    ORDER BY guest_sandbox.created_at DESC, guest_sandbox.tree_id DESC
    OFFSET %(keep)s
)
SELECT family_tree.id
FROM family_tree
JOIN stale_sandbox ON stale_sandbox.tree_id = family_tree.id
FOR UPDATE OF family_tree SKIP LOCKED
""",
            {"keep": keep},
        )

    def lock_trees_of_inactive_members(self, period: InactivityPeriod) -> None:
        with connections[self._database].cursor() as cursor:
            cursor.execute(
                with_inactive_member("""
SELECT family_tree.id
FROM family_tree
JOIN tree_membership ON tree_membership.tree_id = family_tree.id
JOIN member ON member.id = tree_membership.member_id
WHERE {inactive_member}
ORDER BY family_tree.id
FOR UPDATE OF family_tree
"""),
                inactivity_parameters(period),
            )

    def delete_abandoned_trees_with_everything_in_them(self, period: InactivityPeriod) -> None:
        delete_locked_trees_with_everything_in_them(
            self._database,
            with_inactive_member("""
WITH member_who_stays AS (
    SELECT member.id
    FROM member
    WHERE ({inactive_member}) IS NOT TRUE
),
tree_with_a_member_who_stays AS (
    SELECT DISTINCT tree_membership.tree_id
    FROM tree_membership
    JOIN member_who_stays ON member_who_stays.id = tree_membership.member_id
)
SELECT DISTINCT tree_membership.tree_id AS id
FROM tree_membership
JOIN member ON member.id = tree_membership.member_id
LEFT JOIN tree_with_a_member_who_stays ON tree_with_a_member_who_stays.tree_id = tree_membership.tree_id
WHERE {inactive_member} AND tree_with_a_member_who_stays.tree_id IS NULL
"""),
            inactivity_parameters(period),
        )

    def lock_trees_of_member(self, member_id: MemberId) -> None:
        with connections[self._database].cursor() as cursor:
            cursor.execute(
                """
SELECT family_tree.id
FROM family_tree
JOIN tree_membership ON tree_membership.tree_id = family_tree.id
WHERE tree_membership.member_id = %(member_id)s
ORDER BY family_tree.id
FOR UPDATE OF family_tree
""",
                {"member_id": member_id},
            )

    def delete_trees_whose_only_member_is(self, member_id: MemberId) -> None:
        delete_locked_trees_with_everything_in_them(
            self._database,
            """
SELECT tree_membership.tree_id AS id
FROM tree_membership
LEFT JOIN tree_membership AS other_membership
    ON other_membership.tree_id = tree_membership.tree_id
    AND other_membership.member_id <> tree_membership.member_id
WHERE tree_membership.member_id = %(member_id)s AND other_membership.tree_id IS NULL
""",
            {"member_id": member_id},
        )

    def _memberships(self) -> QuerySet[TreeMembershipRecord]:
        return TreeMembershipRecord.objects.using(self._database)

    def _sandboxes(self) -> QuerySet[GuestSandboxRecord]:
        return GuestSandboxRecord.objects.using(self._database)

    def _records(self) -> QuerySet[FamilyTreeRecord]:
        return FamilyTreeRecord.objects.using(self._database)

    def _summary_rows_of_tree_page(self, parameters: Mapping[str, int]) -> list[dict[str, Any]]:
        with connections[self._database].cursor() as cursor:
            cursor.execute(
                """
WITH tree_page AS (
    SELECT family_tree.id, family_tree.name
    FROM tree_membership JOIN family_tree ON family_tree.id = tree_membership.tree_id
    WHERE tree_membership.member_id = %(member_id)s
    ORDER BY lower(family_tree.name), family_tree.id OFFSET %(offset)s LIMIT %(limit)s
),
people_of_tree AS (
    SELECT person.tree_id, count(*) AS people_count
    FROM person JOIN tree_page ON tree_page.id = person.tree_id GROUP BY person.tree_id
)
SELECT
    tree_page.id, tree_page.name, COALESCE(people_of_tree.people_count, 0) AS people_count,
    count(*) AS member_count,
    (array_agg(member.full_name ORDER BY tree_membership.created_at, tree_membership.member_id))
        [:%(names_on_a_card)s] AS first_member_full_names
FROM tree_page
JOIN tree_membership ON tree_membership.tree_id = tree_page.id
JOIN member ON member.id = tree_membership.member_id
LEFT JOIN people_of_tree ON people_of_tree.tree_id = tree_page.id
GROUP BY tree_page.id, tree_page.name, people_of_tree.people_count
ORDER BY lower(tree_page.name), tree_page.id
""",
                parameters,
            )
            return fetch_rows_as_mappings(cursor)


def delete_locked_trees_with_everything_in_them(
    database_alias: str, family_trees_to_delete: str, parameters: Mapping[str, int]
) -> None:
    with connections[database_alias].cursor() as cursor:
        cursor.execute(
            f"CREATE TEMPORARY TABLE family_tree_to_delete ON COMMIT DROP AS {family_trees_to_delete}",
            parameters,
        )
        _delete_family_trees_to_delete_with_everything_in_them(cursor)
        cursor.execute("DROP TABLE family_tree_to_delete")


def _delete_family_trees_to_delete_with_everything_in_them(cursor: CursorWrapper) -> None:
    cursor.execute("""
WITH deleted_photo AS (
    DELETE FROM person_photo USING family_tree_to_delete WHERE person_photo.tree_id = family_tree_to_delete.id
),
deleted_parent_link AS (
    DELETE FROM parent_link USING family_tree_to_delete WHERE parent_link.tree_id = family_tree_to_delete.id
),
deleted_partnership AS (
    DELETE FROM partnership USING family_tree_to_delete WHERE partnership.tree_id = family_tree_to_delete.id
),
deleted_invitation AS (
    DELETE FROM tree_invitation USING family_tree_to_delete
    WHERE tree_invitation.tree_id = family_tree_to_delete.id
),
deleted_membership AS (
    DELETE FROM tree_membership USING family_tree_to_delete
    WHERE tree_membership.tree_id = family_tree_to_delete.id
),
deleted_sandbox AS (
    DELETE FROM guest_sandbox USING family_tree_to_delete
    WHERE guest_sandbox.tree_id = family_tree_to_delete.id
),
deleted_person AS (
    DELETE FROM person USING family_tree_to_delete WHERE person.tree_id = family_tree_to_delete.id
)
DELETE FROM family_tree USING family_tree_to_delete WHERE family_tree.id = family_tree_to_delete.id
""")
