from functools import partial
from types import TracebackType
from typing import Any, Self
from unittest.mock import create_autospec


class JournaledUnitOfWork:
    def __init__(self, journal: list[str]) -> None:
        self._journal = journal

    def __enter__(self) -> Self:
        self._journal.append("begin")
        return self

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self._journal.append("end")

    def commit(self) -> None:
        self._journal.append("commit")


def journaled(port: type[Any], journal: list[str], *step_names: str) -> Any:
    repository = create_autospec(port, instance=True)
    for name in step_names:
        getattr(repository, name).side_effect = partial(record_step, journal, name)
    return repository


def record_step(journal: list[str], name: str, *_args: object, **_keyword_args: object) -> None:
    journal.append(name)
