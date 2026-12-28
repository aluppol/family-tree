from dataclasses import dataclass
from datetime import UTC, datetime

import pytest
from django.db import connection, migrations, transaction
from django.db.backends.base.schema import BaseDatabaseSchemaEditor
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.operations.base import Operation
from django.db.migrations.state import ProjectState

LEGACY = [("people", "0001_initial")]
SHARED_TREES = ("people", "0008_2026_12_25_shared_trees")
BEFORE_SHARED_TREES = [("people", "0007_every_partnership_is_a_marriage")]
MEMBER_TREE_STARTED = datetime(2026, 3, 1, 10, 0, tzinfo=UTC)
MEMBER_LAST_ACTIVE = datetime(2026, 11, 20, 8, 30, tzinfo=UTC)
SANDBOX_STARTED = datetime(2026, 12, 20, 4, 20, tzinfo=UTC)
LEGACY_ROWS = [
    (1, "Robert", "Darwin", "1766-05-30T00:00:00Z", None, None),
    (2, "Susannah", "Wedgwood", "1765-01-03T00:00:00Z", None, None),
    (3, "Charles", "Darwin", "1809-02-12T00:00:00Z", 1, 2),
    (4, "Loop", "Self", "1900-01-01T00:00:00Z", 4, None),
]


def migrate_to(targets: list[tuple[str, str]]) -> None:
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(targets)


def latest_migrations() -> list[tuple[str, str]]:
    leaves: list[tuple[str, str]] = MigrationExecutor(connection).loader.graph.leaf_nodes("people")
    return leaves


def insert_legacy_people() -> None:
    with connection.cursor() as cursor:
        for row in LEGACY_ROWS:
            cursor.execute(
                'INSERT INTO "people"."people"'
                " (id, name, family_name, birthday, father_id_id, mother_id_id, created_at)"
                " VALUES (%s, %s, %s, %s, %s, %s, now())",
                row,
            )


def fetch(sql: str, parameters: tuple[int, ...] = ()) -> list[tuple[object, ...]]:
    with connection.cursor() as cursor:
        cursor.execute(sql, parameters)
        return list(cursor.fetchall())


@dataclass(frozen=True, slots=True, kw_only=True)
class TreesFromBeforeSharedTrees:
    member_tree_id: int
    member_home_person_id: int
    sandbox_tree_id: int
    sandbox_home_person_id: int


@pytest.mark.django_db(transaction=True)
def test_legacy_people_move_into_a_tree_that_no_member_and_no_guest_reaches() -> None:
    migrate_to(LEGACY)
    insert_legacy_people()
    migrate_to(latest_migrations())
    assert fetch("SELECT name FROM family_tree") == [("Family tree",)]
    assert fetch("SELECT count(*) FROM tree_membership UNION ALL SELECT count(*) FROM guest_sandbox") == [
        (0,),
        (0,),
    ]
    people = fetch(
        "SELECT id, given_names, surname, sex, birth_date, birth_sort_date::text FROM person ORDER BY id"
    )
    assert people == [
        (1, "Robert", "Darwin", "male", "30 MAY 1766", "1766-05-30"),
        (2, "Susannah", "Wedgwood", "female", "3 JAN 1765", "1765-01-03"),
        (3, "Charles", "Darwin", "unknown", "12 FEB 1809", "1809-02-12"),
        (4, "Loop", "Self", "male", "1 JAN 1900", "1900-01-01"),
    ]
    assert fetch("SELECT parent_id, child_id, kind FROM parent_link ORDER BY parent_id") == [
        (1, 3, "birth"),
        (2, 3, "birth"),
    ]
    assert fetch("SELECT count(*) FROM information_schema.schemata WHERE schema_name = 'people'") == [(0,)]


def insert_returning_id(sql: str, parameters: tuple[int | str, ...]) -> int:
    with connection.cursor() as cursor:
        cursor.execute(f"{sql} RETURNING id", parameters)
        row = cursor.fetchone()
    assert row is not None
    row_id: int = row[0]
    return row_id


def insert_person(tree_id: int, given_names: str) -> int:
    return insert_returning_id(
        "INSERT INTO person"
        " (tree_id, given_names, surname, sex, birth_place, is_deceased, death_place, biography)"
        " VALUES (%s, %s, '', 'unknown', '', false, '', '')",
        (tree_id, given_names),
    )


@pytest.mark.django_db(transaction=True)
def test_every_partnership_becomes_a_marriage() -> None:
    migrate_to([("people", "0006_member_activity")])
    tree_id = insert_returning_id(
        "INSERT INTO family_tree (owner_kind, owner_key) VALUES (%s, %s)", ("member", "couple")
    )
    partners = (tree_id, insert_person(tree_id, "Milan"), insert_person(tree_id, "Mara"))
    insert_returning_id(
        "INSERT INTO partnership (tree_id, first_partner_id, second_partner_id, kind, start_place)"
        " VALUES (%s, %s, %s, 'partnership', '')",
        partners,
    )
    migrate_to(latest_migrations())
    assert fetch("SELECT kind FROM partnership") == [("marriage",)]


@pytest.mark.django_db(transaction=True)
def test_a_member_whose_tree_predates_activity_tracking_has_no_activity_and_no_administrator_mark() -> None:
    migrate_to([("people", "0005_drop_legacy_columns")])
    with connection.cursor() as cursor:
        cursor.execute("INSERT INTO family_tree (owner_kind, owner_key) VALUES ('member', 'early')")
    migrate_to(latest_migrations())
    rows = fetch("SELECT subject, last_active_at, was_seen_as_administrator FROM member")
    assert rows == [("early", None, False)]


@pytest.mark.django_db(transaction=True)
def test_a_member_tree_becomes_a_family_tree_whose_creator_keeps_its_home_person_date_and_activity() -> None:
    migrate_to(BEFORE_SHARED_TREES)
    trees = insert_trees_from_before_shared_trees()
    migrate_to(latest_migrations())
    assert fetch("SELECT name FROM family_tree WHERE id = %s", (trees.member_tree_id,)) == [("Family tree",)]
    assert fetch(
        "SELECT tree_membership.tree_id, member.subject, tree_membership.inviter_id,"
        " tree_membership.home_person_id, tree_membership.last_opened_at, tree_membership.created_at"
        " FROM tree_membership JOIN member ON member.id = tree_membership.member_id"
    ) == [
        (trees.member_tree_id, "albert-subject", None, trees.member_home_person_id, None, MEMBER_TREE_STARTED)
    ]
    assert fetch(
        "SELECT subject, full_name, last_active_at, was_seen_as_administrator, created_at FROM member"
    ) == [("albert-subject", None, MEMBER_LAST_ACTIVE, True, MEMBER_TREE_STARTED)]


@pytest.mark.django_db(transaction=True)
def test_a_guest_tree_becomes_a_sandbox_named_rulers_of_russia_with_its_session_key_and_home_person() -> None:
    migrate_to(BEFORE_SHARED_TREES)
    trees = insert_trees_from_before_shared_trees()
    migrate_to(latest_migrations())
    assert fetch("SELECT name FROM family_tree WHERE id = %s", (trees.sandbox_tree_id,)) == [
        ("Rulers of Russia",)
    ]
    assert fetch("SELECT tree_id, session_key, home_person_id, created_at FROM guest_sandbox") == [
        (trees.sandbox_tree_id, "guest-session-7", trees.sandbox_home_person_id, SANDBOX_STARTED)
    ]
    assert fetch("SELECT count(*) FROM tree_membership WHERE tree_id = %s", (trees.sandbox_tree_id,)) == [
        (0,)
    ]


@pytest.mark.django_db
def test_after_shared_trees_a_family_tree_has_no_owner_home_person_or_activity_column() -> None:
    columns = fetch(
        "SELECT column_name FROM information_schema.columns"
        " WHERE table_schema = 'public' AND table_name = 'family_tree' ORDER BY ordinal_position"
    )
    assert columns == [("id",), ("created_at",), ("name",), ("updated_at",), ("change_count",)]


@pytest.mark.django_db(transaction=True)
def test_running_the_data_steps_of_shared_trees_again_changes_no_row() -> None:
    migrate_to(BEFORE_SHARED_TREES)
    insert_trees_from_before_shared_trees()
    with transaction.atomic():
        data_steps = apply_shared_trees_through_its_data_steps()
        moved = rows_the_data_steps_write()
        with connection.cursor() as cursor:
            cursor.execute(data_steps)
        moved_again = rows_the_data_steps_write()
        transaction.set_rollback(True)
    migrate_to(latest_migrations())
    assert moved_again == moved


def insert_trees_from_before_shared_trees() -> TreesFromBeforeSharedTrees:
    member_tree_id = insert_returning_id(
        "INSERT INTO family_tree"
        " (owner_kind, owner_key, created_at, last_active_at, was_seen_as_administrator)"
        " VALUES ('member', 'albert-subject', %s, %s, true)",
        (MEMBER_TREE_STARTED.isoformat(), MEMBER_LAST_ACTIVE.isoformat()),
    )
    sandbox_tree_id = insert_returning_id(
        "INSERT INTO family_tree (owner_kind, owner_key, created_at) VALUES ('guest', 'guest-session-7', %s)",
        (SANDBOX_STARTED.isoformat(),),
    )
    trees = TreesFromBeforeSharedTrees(
        member_tree_id=member_tree_id,
        member_home_person_id=insert_person(member_tree_id, "Albert"),
        sandbox_tree_id=sandbox_tree_id,
        sandbox_home_person_id=insert_person(sandbox_tree_id, "Nicholas"),
    )
    with connection.cursor() as cursor:
        for tree_id, person_id in (
            (trees.member_tree_id, trees.member_home_person_id),
            (trees.sandbox_tree_id, trees.sandbox_home_person_id),
        ):
            cursor.execute("UPDATE family_tree SET home_person_id = %s WHERE id = %s", (person_id, tree_id))
    return trees


def apply_shared_trees_through_its_data_steps() -> str:
    executor = MigrationExecutor(connection)
    operations = executor.loader.get_migration(*SHARED_TREES).operations
    data_steps = next(operation for operation in operations if isinstance(operation, migrations.RunSQL))
    state = executor.loader.project_state(BEFORE_SHARED_TREES)
    with connection.schema_editor(atomic=False) as editor:
        for operation in operations[: operations.index(data_steps) + 1]:
            state = state_after(operation, editor, state)
    assert isinstance(data_steps.sql, str)
    return data_steps.sql


def state_after(operation: Operation, editor: BaseDatabaseSchemaEditor, state: ProjectState) -> ProjectState:
    next_state = state.clone()
    operation.state_forwards("people", next_state)
    operation.database_forwards("people", editor, state, next_state)
    return next_state


def rows_the_data_steps_write() -> list[list[tuple[object, ...]]]:
    return [
        fetch("SELECT * FROM member ORDER BY id"),
        fetch("SELECT * FROM tree_membership ORDER BY tree_id, member_id"),
        fetch("SELECT * FROM guest_sandbox ORDER BY tree_id"),
        fetch("SELECT id, name FROM family_tree ORDER BY id"),
    ]
