import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import contextmanager
from functools import partial

import pytest
from django.db import DatabaseError, DataError, connections, transaction
from psycopg.errors import LockNotAvailable

from family_tree.adapters.persistence import gate
from family_tree.adapters.persistence.exported_trees import DjangoExportedTree
from family_tree.adapters.persistence.gate import (
    ONE_EXPORT_AT_A_TIME,
    ONE_FILE_READ_AT_A_TIME,
    InterchangeGateRule,
    PostgresInterchangeGate,
)
from family_tree.adapters.persistence.people import DjangoPersonRepository
from family_tree.dependencies import container
from family_tree.domain.errors import ServiceBusy
from tests.api.builders import error_code, error_message, open_sandbox, upload, visitors_gedcom
from tests.concurrency import STILL_WAITING_SECONDS, WAIT_SECONDS, held_open, run_and_close
from tests.conftest import ClientFactory

DATABASE = "default"
FILE_READING_BUSY = (
    "gedcom.busy",
    "Another family tree file is being read right now; try again in a minute.",
)
EXPORT_BUSY = (
    "gedcom.export_busy",
    "Another family tree is being exported right now; try again in a minute.",
)
SHORT_WAIT_MILLISECONDS = 500
WELL_INSIDE_THE_SHORT_WAIT_SECONDS = 0.25
GATE_RULES = [
    pytest.param(ONE_FILE_READ_AT_A_TIME, id="one file read at a time"),
    pytest.param(ONE_EXPORT_AT_A_TIME, id="one export at a time"),
]
GATE_RULES_WITH_THEIR_CODES = [
    pytest.param(ONE_FILE_READ_AT_A_TIME, "gedcom.busy", id="one file read at a time"),
    pytest.param(ONE_EXPORT_AT_A_TIME, "gedcom.export_busy", id="one export at a time"),
]
EXPORT_FORMATS = ["gedcom-5.5.1", "gedcom-7.0", "gedzip"]


@pytest.mark.django_db(transaction=True)
def test_an_import_waits_while_another_file_is_read_and_then_succeeds(client_for: ClientFactory) -> None:
    visitor, tree = open_sandbox(client_for, "second")
    with ThreadPoolExecutor(max_workers=1) as requests:
        with gate_held_open(ONE_FILE_READ_AT_A_TIME):
            pending = requests.submit(
                run_and_close,
                lambda: upload(visitor, f"/api/trees/{tree.id}/gedcom/import/", visitors_gedcom(1)),
            )
            assert not wait([pending], timeout=STILL_WAITING_SECONDS).done
        assert pending.result(timeout=WAIT_SECONDS).status_code == 201


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("path", ["gedcom/preview/", "gedcom/import/"])
def test_a_file_that_cannot_be_read_in_time_is_answered_busy(
    client_for: ClientFactory, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    monkeypatch.setattr(gate, "WAIT_MILLISECONDS", SHORT_WAIT_MILLISECONDS)
    visitor, tree = open_sandbox(client_for, "busy")
    with ThreadPoolExecutor(max_workers=1) as requests, gate_held_open(ONE_FILE_READ_AT_A_TIME):
        pending = requests.submit(
            run_and_close, lambda: upload(visitor, f"/api/trees/{tree.id}/{path}", visitors_gedcom(1))
        )
        response = pending.result(timeout=WAIT_SECONDS)
    assert (response.status_code, error_code(response), error_message(response)) == (503, *FILE_READING_BUSY)
    assert response.headers["Retry-After"] == "60"


@pytest.mark.django_db(transaction=True)
def test_a_second_export_waits_then_is_refused_with_its_own_code(
    client_for: ClientFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(gate, "WAIT_MILLISECONDS", SHORT_WAIT_MILLISECONDS)
    visitor, tree = open_sandbox(client_for, "second-export")
    with ThreadPoolExecutor(max_workers=1) as requests, gate_held_open(ONE_EXPORT_AT_A_TIME):
        pending = requests.submit(
            run_and_close, lambda: visitor.get(f"/api/trees/{tree.id}/gedcom/export/", {"format": "gedzip"})
        )
        assert not wait([pending], timeout=WELL_INSIDE_THE_SHORT_WAIT_SECONDS).done
        response = pending.result(timeout=WAIT_SECONDS)
    assert (response.status_code, error_code(response), error_message(response)) == (503, *EXPORT_BUSY)
    assert response.headers["Retry-After"] == "60"


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("export_format", EXPORT_FORMATS)
def test_an_export_never_waits_behind_a_file_being_read(
    client_for: ClientFactory, monkeypatch: pytest.MonkeyPatch, export_format: str
) -> None:
    monkeypatch.setattr(gate, "WAIT_MILLISECONDS", SHORT_WAIT_MILLISECONDS)
    visitor, tree = open_sandbox(client_for, "exporting")
    with gate_held_open(ONE_FILE_READ_AT_A_TIME):
        response = visitor.get(f"/api/trees/{tree.id}/gedcom/export/", {"format": export_format})
        assert (response.status_code, len(response.getvalue()) > 0) == (200, True)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("path", "status"), [("gedcom/preview/", 200), ("gedcom/import/", 201)])
def test_a_preview_or_an_import_never_waits_behind_an_export(
    client_for: ClientFactory, monkeypatch: pytest.MonkeyPatch, path: str, status: int
) -> None:
    monkeypatch.setattr(gate, "WAIT_MILLISECONDS", SHORT_WAIT_MILLISECONDS)
    visitor, tree = open_sandbox(client_for, "reading")
    with gate_held_open(ONE_EXPORT_AT_A_TIME):
        assert upload(visitor, f"/api/trees/{tree.id}/{path}", visitors_gedcom(1)).status_code == status


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("path", "payload", "status"),
    [
        ("gedcom/preview/", visitors_gedcom(1), 200),
        ("gedcom/preview/", b"not a family tree", 400),
        ("gedcom/import/", visitors_gedcom(1), 201),
        ("gedcom/import/", b"not a family tree", 400),
        ("gedcom/import/", visitors_gedcom(200), 400),
    ],
    ids=["preview", "unreadable preview", "import", "unreadable import", "import past the allowance"],
)
def test_the_gate_is_open_again_after_every_answer(
    client_for: ClientFactory, path: str, payload: bytes, status: int
) -> None:
    visitor, tree = open_sandbox(client_for, "after")
    assert upload(visitor, f"/api/trees/{tree.id}/{path}", payload).status_code == status
    assert gate_is_open(ONE_FILE_READ_AT_A_TIME) is True


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("export_format", EXPORT_FORMATS)
def test_the_export_gate_is_open_while_the_file_is_still_being_sent(
    client_for: ClientFactory, export_format: str
) -> None:
    visitor, tree = open_sandbox(client_for, "after-export")
    response = visitor.get(f"/api/trees/{tree.id}/gedcom/export/", {"format": export_format})
    assert gate_is_open(ONE_EXPORT_AT_A_TIME) is True
    assert (response.status_code, len(response.getvalue()) > 0) == (200, True)


@pytest.mark.django_db(transaction=True)
def test_the_gate_is_open_again_after_the_database_refuses_the_write_and_the_next_import_succeeds(
    client_for: ClientFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    visitor, tree = open_sandbox(client_for, "failing")
    with monkeypatch.context() as patched:
        patched.setattr(DjangoPersonRepository, "add_many", refused_by_the_database)
        with pytest.raises(DataError, match=r"division by zero"):
            upload(visitor, f"/api/trees/{tree.id}/gedcom/import/", visitors_gedcom(1))
    assert gate_is_open(ONE_FILE_READ_AT_A_TIME) is True
    assert upload(visitor, f"/api/trees/{tree.id}/gedcom/import/", visitors_gedcom(1)).status_code == 201


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("export_format", EXPORT_FORMATS)
def test_the_export_gate_is_open_again_after_the_database_refuses_the_reading_and_the_next_export_succeeds(
    client_for: ClientFactory, monkeypatch: pytest.MonkeyPatch, export_format: str
) -> None:
    visitor, tree = open_sandbox(client_for, "failing-export")
    with monkeypatch.context() as patched:
        patched.setattr(DjangoExportedTree, "relationships", refused_by_the_database)
        with pytest.raises(DataError, match=r"division by zero"):
            visitor.get(f"/api/trees/{tree.id}/gedcom/export/", {"format": export_format})
    assert gate_is_open(ONE_EXPORT_AT_A_TIME) is True
    response = visitor.get(f"/api/trees/{tree.id}/gedcom/export/", {"format": export_format})
    assert (response.status_code, len(response.getvalue()) > 0) == (200, True)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("gate_rule", "code"), GATE_RULES_WITH_THEIR_CODES)
def test_a_wait_for_the_gate_is_ended_by_the_database_lock_timeout(
    monkeypatch: pytest.MonkeyPatch, gate_rule: InterchangeGateRule, code: str
) -> None:
    monkeypatch.setattr(gate, "WAIT_MILLISECONDS", SHORT_WAIT_MILLISECONDS)
    with gate_held_open(gate_rule), ThreadPoolExecutor(max_workers=1) as waiter:
        refusal = waiter.submit(run_and_close, partial(refusal_at_the_gate, gate_rule)).result(
            timeout=WAIT_SECONDS
        )
    assert (refusal.code, isinstance(database_cause_of(refusal), LockNotAvailable)) == (code, True)


@pytest.mark.django_db(transaction=True)
def test_an_import_holds_the_gate_until_its_write_is_done(
    client_for: ClientFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(gate, "WAIT_MILLISECONDS", SHORT_WAIT_MILLISECONDS)
    writer, tree = open_sandbox(client_for, "writer")
    reader, reader_tree = open_sandbox(client_for, "reader")
    with ThreadPoolExecutor(max_workers=2) as requests:
        with held_open(lambda: container().family_trees.lock(tree)):
            importing = requests.submit(
                run_and_close,
                lambda: upload(writer, f"/api/trees/{tree.id}/gedcom/import/", visitors_gedcom(1)),
            )
            assert not wait([importing], timeout=STILL_WAITING_SECONDS).done
            previewing = requests.submit(
                run_and_close,
                lambda: upload(reader, f"/api/trees/{reader_tree.id}/gedcom/preview/", visitors_gedcom(1)),
            )
            assert previewing.result(timeout=WAIT_SECONDS).status_code == 503
        assert importing.result(timeout=WAIT_SECONDS).status_code == 201
    assert gate_is_open(ONE_FILE_READ_AT_A_TIME) is True


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("gate_rule", GATE_RULES)
def test_a_connection_that_ends_while_holding_the_gate_leaves_it_open(gate_rule: InterchangeGateRule) -> None:
    with ThreadPoolExecutor(max_workers=1) as holder:
        assert (
            holder.submit(run_and_close, partial(took_the_gate, gate_rule)).result(timeout=WAIT_SECONDS)
            is True
        )
    assert gate_is_open(gate_rule) is True


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("gate_rule", GATE_RULES)
def test_the_gate_ends_its_database_session_when_its_unlock_does_not_succeed(
    gate_rule: InterchangeGateRule,
) -> None:
    with ThreadPoolExecutor(max_workers=1) as holder:
        is_closed = holder.submit(
            run_and_close, partial(is_session_closed_after_a_failed_unlock, gate_rule)
        ).result(timeout=WAIT_SECONDS)
    assert (is_closed, gate_is_open(gate_rule)) == (True, True)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("gate_rule", GATE_RULES)
def test_the_gate_opens_when_its_session_breaks_before_the_unlock(gate_rule: InterchangeGateRule) -> None:
    with ThreadPoolExecutor(max_workers=1) as holder:
        is_closed = holder.submit(
            run_and_close, partial(is_session_closed_after_a_broken_unlock, gate_rule)
        ).result(timeout=WAIT_SECONDS)
    assert (is_closed, gate_is_open(gate_rule)) == (True, True)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("gate_rule", GATE_RULES)
def test_a_database_error_while_taking_the_gate_ends_the_session(gate_rule: InterchangeGateRule) -> None:
    with ThreadPoolExecutor(max_workers=1) as taker:
        is_closed = taker.submit(
            run_and_close, partial(is_session_closed_after_a_broken_take, gate_rule)
        ).result(timeout=WAIT_SECONDS)
    assert (is_closed, gate_is_open(gate_rule)) == (True, True)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("gate_rule", GATE_RULES)
def test_the_gate_is_never_taken_inside_another_transaction(gate_rule: InterchangeGateRule) -> None:
    with (
        transaction.atomic(),
        pytest.raises(RuntimeError, match="durable"),
        PostgresInterchangeGate(DATABASE, gate_rule).admit(),
    ):
        pass


@contextmanager
def gate_held_open(gate_rule: InterchangeGateRule) -> Iterator[None]:
    started, finish = threading.Event(), threading.Event()

    def hold() -> None:
        try:
            with PostgresInterchangeGate(DATABASE, gate_rule).admit():
                started.set()
                finish.wait(WAIT_SECONDS)
        finally:
            connections[DATABASE].close()

    with ThreadPoolExecutor(max_workers=1) as holder:
        holding = holder.submit(hold)
        try:
            assert started.wait(WAIT_SECONDS)
            yield
        finally:
            finish.set()
        holding.result(timeout=WAIT_SECONDS)


def gate_is_open(gate_rule: InterchangeGateRule) -> bool:
    with ThreadPoolExecutor(max_workers=1) as probe:
        return probe.submit(run_and_close, partial(took_and_returned_the_gate, gate_rule)).result(
            timeout=WAIT_SECONDS
        )


def took_and_returned_the_gate(gate_rule: InterchangeGateRule) -> bool:
    took = took_the_gate(gate_rule)
    if took:
        with connections[DATABASE].cursor() as cursor:
            cursor.execute("SELECT pg_advisory_unlock(%s)", [gate_rule.lock_key])
    return took


def took_the_gate(gate_rule: InterchangeGateRule) -> bool:
    with connections[DATABASE].cursor() as cursor:
        cursor.execute("SELECT pg_try_advisory_lock(%s)", [gate_rule.lock_key])
        row = cursor.fetchone()
    return row is not None and bool(row[0])


def is_session_closed_after_a_failed_unlock(gate_rule: InterchangeGateRule) -> bool:
    with PostgresInterchangeGate(DATABASE, gate_rule).admit(), connections[DATABASE].cursor() as cursor:
        cursor.execute("SELECT pg_advisory_unlock(%s)", [gate_rule.lock_key])
    return connections[DATABASE].connection is None


def is_session_closed_after_a_broken_unlock(gate_rule: InterchangeGateRule) -> bool:
    with PostgresInterchangeGate(DATABASE, gate_rule).admit():
        break_the_session()
    return connections[DATABASE].connection is None


def is_session_closed_after_a_broken_take(gate_rule: InterchangeGateRule) -> bool:
    connections[DATABASE].ensure_connection()
    break_the_session()
    with pytest.raises(DatabaseError), PostgresInterchangeGate(DATABASE, gate_rule).admit():
        pass
    return connections[DATABASE].connection is None


def break_the_session() -> None:
    connections[DATABASE].connection.close()


def refusal_at_the_gate(gate_rule: InterchangeGateRule) -> ServiceBusy:
    with pytest.raises(ServiceBusy) as raised, PostgresInterchangeGate(DATABASE, gate_rule).admit():
        pass
    return raised.value


def database_cause_of(error: BaseException) -> BaseException | None:
    return None if error.__cause__ is None else error.__cause__.__cause__


def refused_by_the_database(*_arguments: object) -> None:
    with connections[DATABASE].cursor() as cursor:
        cursor.execute("SELECT 1 / 0")
