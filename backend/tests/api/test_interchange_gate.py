import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import contextmanager

import pytest
from django.db import DatabaseError, DataError, connections, transaction
from psycopg.errors import LockNotAvailable

from family_tree.adapters.persistence import gate
from family_tree.adapters.persistence.gate import INTERCHANGE_GATE_KEY, PostgresInterchangeGate
from family_tree.adapters.persistence.people import DjangoPersonRepository
from family_tree.dependencies import container
from family_tree.domain.errors import ServiceBusy
from tests.api.builders import error_code, error_message, open_sandbox, upload, visitors_gedcom
from tests.concurrency import STILL_WAITING_SECONDS, WAIT_SECONDS, held_open, run_and_close
from tests.conftest import ClientFactory

DATABASE = "default"
BUSY = ("gedcom.busy", "Another family tree file is being read right now; try again in a minute.")
SHORT_WAIT_MILLISECONDS = 500


@pytest.mark.django_db(transaction=True)
def test_an_import_waits_while_another_file_is_read_and_then_succeeds(client_for: ClientFactory) -> None:
    visitor, _ = open_sandbox(client_for, "second")
    with ThreadPoolExecutor(max_workers=1) as requests:
        with gate_held_open():
            pending = requests.submit(
                run_and_close, lambda: upload(visitor, "/api/gedcom/import/", visitors_gedcom(1))
            )
            assert not wait([pending], timeout=STILL_WAITING_SECONDS).done
        assert pending.result(timeout=WAIT_SECONDS).status_code == 201


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("path", ["/api/gedcom/preview/", "/api/gedcom/import/"])
def test_a_file_that_cannot_be_read_in_time_is_answered_busy(
    client_for: ClientFactory, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    monkeypatch.setattr(gate, "WAIT_MILLISECONDS", SHORT_WAIT_MILLISECONDS)
    visitor, _ = open_sandbox(client_for, "busy")
    with ThreadPoolExecutor(max_workers=1) as requests, gate_held_open():
        pending = requests.submit(run_and_close, lambda: upload(visitor, path, visitors_gedcom(1)))
        response = pending.result(timeout=WAIT_SECONDS)
    assert (response.status_code, error_code(response), error_message(response)) == (503, *BUSY)
    assert response.headers["Retry-After"] == "60"


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("path", "payload", "status"),
    [
        ("/api/gedcom/preview/", visitors_gedcom(1), 200),
        ("/api/gedcom/preview/", b"not a family tree", 400),
        ("/api/gedcom/import/", visitors_gedcom(1), 201),
        ("/api/gedcom/import/", b"not a family tree", 400),
        ("/api/gedcom/import/", visitors_gedcom(200), 400),
    ],
    ids=["preview", "unreadable preview", "import", "unreadable import", "import past the allowance"],
)
def test_the_gate_is_open_again_after_every_answer(
    client_for: ClientFactory, path: str, payload: bytes, status: int
) -> None:
    visitor, _ = open_sandbox(client_for, "after")
    assert upload(visitor, path, payload).status_code == status
    assert gate_is_open() is True


@pytest.mark.django_db(transaction=True)
def test_the_gate_is_open_again_after_the_database_refuses_the_write_and_the_next_import_succeeds(
    client_for: ClientFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    visitor, _ = open_sandbox(client_for, "failing")
    with monkeypatch.context() as patched:
        patched.setattr(DjangoPersonRepository, "add_many", refused_write)
        with pytest.raises(DataError, match=r"division by zero"):
            upload(visitor, "/api/gedcom/import/", visitors_gedcom(1))
    assert gate_is_open() is True
    assert upload(visitor, "/api/gedcom/import/", visitors_gedcom(1)).status_code == 201


@pytest.mark.django_db(transaction=True)
def test_a_wait_for_the_gate_is_ended_by_the_database_lock_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gate, "WAIT_MILLISECONDS", SHORT_WAIT_MILLISECONDS)
    with gate_held_open(), ThreadPoolExecutor(max_workers=1) as waiter:
        refusal = waiter.submit(run_and_close, refusal_at_the_gate).result(timeout=WAIT_SECONDS)
    assert (refusal.code, isinstance(database_cause_of(refusal), LockNotAvailable)) == ("gedcom.busy", True)


@pytest.mark.django_db(transaction=True)
def test_an_import_holds_the_gate_until_its_write_is_done(
    client_for: ClientFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(gate, "WAIT_MILLISECONDS", SHORT_WAIT_MILLISECONDS)
    writer, tree = open_sandbox(client_for, "writer")
    reader, _ = open_sandbox(client_for, "reader")
    with ThreadPoolExecutor(max_workers=2) as requests:
        with held_open(lambda: container().workspaces.lock(tree)):
            importing = requests.submit(
                run_and_close, lambda: upload(writer, "/api/gedcom/import/", visitors_gedcom(1))
            )
            assert not wait([importing], timeout=STILL_WAITING_SECONDS).done
            previewing = requests.submit(
                run_and_close, lambda: upload(reader, "/api/gedcom/preview/", visitors_gedcom(1))
            )
            assert previewing.result(timeout=WAIT_SECONDS).status_code == 503
        assert importing.result(timeout=WAIT_SECONDS).status_code == 201
    assert gate_is_open() is True


@pytest.mark.django_db(transaction=True)
def test_a_connection_that_ends_while_holding_the_gate_leaves_it_open() -> None:
    with ThreadPoolExecutor(max_workers=1) as holder:
        assert holder.submit(run_and_close, took_the_gate).result(timeout=WAIT_SECONDS) is True
    assert gate_is_open() is True


@pytest.mark.django_db(transaction=True)
def test_the_gate_ends_its_database_session_when_its_unlock_does_not_succeed() -> None:
    with ThreadPoolExecutor(max_workers=1) as holder:
        is_closed = holder.submit(run_and_close, is_session_closed_after_a_failed_unlock).result(
            timeout=WAIT_SECONDS
        )
    assert (is_closed, gate_is_open()) == (True, True)


@pytest.mark.django_db(transaction=True)
def test_the_gate_opens_when_its_session_breaks_before_the_unlock() -> None:
    with ThreadPoolExecutor(max_workers=1) as holder:
        is_closed = holder.submit(run_and_close, is_session_closed_after_a_broken_unlock).result(
            timeout=WAIT_SECONDS
        )
    assert (is_closed, gate_is_open()) == (True, True)


@pytest.mark.django_db(transaction=True)
def test_a_database_error_while_taking_the_gate_ends_the_session() -> None:
    with ThreadPoolExecutor(max_workers=1) as taker:
        is_closed = taker.submit(run_and_close, is_session_closed_after_a_broken_take).result(
            timeout=WAIT_SECONDS
        )
    assert (is_closed, gate_is_open()) == (True, True)


@pytest.mark.django_db(transaction=True)
def test_the_gate_is_never_taken_inside_another_transaction() -> None:
    with (
        transaction.atomic(),
        pytest.raises(RuntimeError, match="durable"),
        PostgresInterchangeGate(DATABASE).admit(),
    ):
        pass


@contextmanager
def gate_held_open() -> Iterator[None]:
    started, finish = threading.Event(), threading.Event()

    def hold() -> None:
        try:
            with PostgresInterchangeGate(DATABASE).admit():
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


def gate_is_open() -> bool:
    with ThreadPoolExecutor(max_workers=1) as probe:
        return probe.submit(run_and_close, took_and_returned_the_gate).result(timeout=WAIT_SECONDS)


def took_and_returned_the_gate() -> bool:
    took = took_the_gate()
    if took:
        with connections[DATABASE].cursor() as cursor:
            cursor.execute("SELECT pg_advisory_unlock(%s)", [INTERCHANGE_GATE_KEY])
    return took


def took_the_gate() -> bool:
    with connections[DATABASE].cursor() as cursor:
        cursor.execute("SELECT pg_try_advisory_lock(%s)", [INTERCHANGE_GATE_KEY])
        row = cursor.fetchone()
    return row is not None and bool(row[0])


def is_session_closed_after_a_failed_unlock() -> bool:
    with PostgresInterchangeGate(DATABASE).admit(), connections[DATABASE].cursor() as cursor:
        cursor.execute("SELECT pg_advisory_unlock(%s)", [INTERCHANGE_GATE_KEY])
    return connections[DATABASE].connection is None


def is_session_closed_after_a_broken_unlock() -> bool:
    with PostgresInterchangeGate(DATABASE).admit():
        break_the_session()
    return connections[DATABASE].connection is None


def is_session_closed_after_a_broken_take() -> bool:
    connections[DATABASE].ensure_connection()
    break_the_session()
    with pytest.raises(DatabaseError), PostgresInterchangeGate(DATABASE).admit():
        pass
    return connections[DATABASE].connection is None


def break_the_session() -> None:
    connections[DATABASE].connection.close()


def refusal_at_the_gate() -> ServiceBusy:
    with pytest.raises(ServiceBusy) as raised, PostgresInterchangeGate(DATABASE).admit():
        pass
    return raised.value


def database_cause_of(error: BaseException) -> BaseException | None:
    return None if error.__cause__ is None else error.__cause__.__cause__


def refused_write(*_arguments: object) -> None:
    with connections[DATABASE].cursor() as cursor:
        cursor.execute("SELECT 1 / 0")
