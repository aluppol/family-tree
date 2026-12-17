from collections.abc import Iterator
from contextlib import contextmanager

from django.db import DatabaseError, connections, transaction
from psycopg.errors import LockNotAvailable

from family_tree.domain.errors import ServiceBusy

INTERCHANGE_GATE_KEY = 4_669_908_281_316_066_627
WAIT_MILLISECONDS = 10_000
BUSY = "Another family tree file is being read right now; try again in a minute."


class PostgresInterchangeGate:
    def __init__(self, database_alias: str) -> None:
        self._database_alias = database_alias

    @contextmanager
    def admit(self) -> Iterator[None]:
        self._take_the_gate()
        try:
            yield
        finally:
            self._open_the_gate()

    def _take_the_gate(self) -> None:
        connection = connections[self._database_alias]
        try:
            with transaction.atomic(using=self._database_alias, durable=True), connection.cursor() as cursor:
                cursor.execute("SELECT set_config('lock_timeout', %s, true)", [f"{WAIT_MILLISECONDS}ms"])
                cursor.execute("SELECT pg_advisory_lock(%s)", [INTERCHANGE_GATE_KEY])
        except DatabaseError as error:
            if isinstance(error.__cause__, LockNotAvailable):
                raise ServiceBusy("gedcom.busy", BUSY) from error
            connection.close()
            raise

    def _open_the_gate(self) -> None:
        connection = connections[self._database_alias]
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_unlock(%s)", [INTERCHANGE_GATE_KEY])
                unlock_row = cursor.fetchone()
        except DatabaseError:
            unlock_row = None
        if unlock_row != (True,):
            connection.close()
