from collections.abc import Callable, Iterable
from dataclasses import dataclass

from family_tree.adapters.gedcom.nodes import GedcomNode
from family_tree.domain.interchange import NOTHING_SKIPPED, SkippedRecord, SkippedRecords


@dataclass(frozen=True, slots=True)
class Mapped[T]:
    value: T
    skipped: SkippedRecords = NOTHING_SKIPPED


@dataclass(frozen=True, slots=True)
class Collected[T]:
    values: tuple[T, ...]
    skipped: SkippedRecords


def collected[Source, T](sources: Iterable[Source], mapping: Callable[[Source], Mapped[T]]) -> Collected[T]:
    values: list[T] = []
    skipped = NOTHING_SKIPPED
    for source in sources:
        mapped = mapping(source)
        values.append(mapped.value)
        skipped = skipped.followed_by(mapped.skipped)
    return Collected(tuple(values), skipped)


def skipped_at(location: str, reason: str) -> SkippedRecords:
    return SkippedRecords(listed=(SkippedRecord(location=location, reason=reason),))


def broken_reference(location: str, pointer: str, record_noun: str) -> SkippedRecords:
    return skipped_at(
        location, f"{pointer} does not point to a {record_noun} in this file, so the link is skipped."
    )


def repeated_identifier(record: GedcomNode) -> SkippedRecord:
    reason = f"Line {record.line_number} repeats the identifier {record.xref}, so that record is skipped."
    return SkippedRecord(location=record.reference(), reason=reason)
