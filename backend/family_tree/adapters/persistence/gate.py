from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from django.db import DatabaseError, connections, transaction
from psycopg.errors import LockNotAvailable

from family_tree.domain.errors import ServiceBusy

FILE_READING_GATE_KEY = 4_669_908_281_316_066_627
EXPORT_GATE_KEY = 6_750_475_657_246_600_853
WAIT_MILLISECONDS = 10_000
FILE_READING_BUSY = "Another family tree file is being read right now; try again in a minute."
EXPORT_BUSY = "Another family tree is being exported right now; try again in a minute."


@dataclass(frozen=True, slots=True)
class InterchangeGateRule:
    lock_key: int
    busy_code: str
    busy_message: str


ONE_FILE_READ_AT_A_TIME = InterchangeGateRule(FILE_READING_GATE_KEY, "gedcom.busy", FILE_READING_BUSY)
ONE_EXPORT_AT_A_TIME = InterchangeGateRule(EXPORT_GATE_KEY, "gedcom.export_busy", EXPORT_BUSY)


class PostgresInterchangeGate:
    def __init__(self, database_alias: str, gate_rule: InterchangeGateRule) -> None:
        self._database_alias = database_alias
        self._gate_rule = gate_rule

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
                cursor.execute("SELECT pg_advisory_lock(%s)", [self._gate_rule.lock_key])
        except DatabaseError as error:
            if isinstance(error.__cause__, LockNotAvailable):
                raise ServiceBusy(self._gate_rule.busy_code, self._gate_rule.busy_message) from error
            connection.close()
            raise

    def _open_the_gate(self) -> None:
        connection = connections[self._database_alias]
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_unlock(%s)", [self._gate_rule.lock_key])
                unlock_row = cursor.fetchone()
        except DatabaseError:
            unlock_row = None
        if unlock_row != (True,):
            connection.close()
