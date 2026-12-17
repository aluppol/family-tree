import re
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from itertools import chain
from operator import methodcaller

from family_tree.adapters.gedcom.limits import MAX_VALUE_CHARACTERS
from family_tree.adapters.gedcom.lines import GedcomLine
from family_tree.adapters.gedcom.nodes import GedcomFile, GedcomNode

_POINTER = re.compile(r"@[^@#\s][^@]*@")


class GedcomVersion(StrEnum):
    GEDCOM_551 = "5.5.1"
    GEDCOM_7 = "7.0"


@dataclass(frozen=True, slots=True, kw_only=True)
class _TextRules:
    continuation_tags: frozenset[str]
    unescape: Callable[[str], str]


@dataclass(frozen=True, slots=True, kw_only=True)
class _LinesSplitAtHeader:
    header: tuple[GedcomLine, ...]
    later_lines: Iterator[GedcomLine]


def build_gedcom_file(lines: Iterable[GedcomLine]) -> GedcomFile:
    split = _split_at_header(iter(lines))
    records = _build_records(
        chain(split.header, split.later_lines), _RULES_BY_VERSION[_version_of(split.header)]
    )
    records_by_xref = {record.xref: record for record in reversed(records) if record.xref is not None}
    return GedcomFile(records=records, records_by_xref=records_by_xref)


def _split_at_header(lines: Iterator[GedcomLine]) -> _LinesSplitAtHeader:
    header = [next(lines)]
    for line in lines:
        if line.level == 0:
            return _LinesSplitAtHeader(header=tuple(header), later_lines=chain((line,), lines))
        header.append(line)
    return _LinesSplitAtHeader(header=tuple(header), later_lines=iter(()))


def _version_of(header: Sequence[GedcomLine]) -> GedcomVersion:
    declared = _declared_version(header)
    return GedcomVersion.GEDCOM_7 if declared.startswith("7") else GedcomVersion.GEDCOM_551


def _declared_version(header: Sequence[GedcomLine]) -> str:
    form_start = next((index for index, line in enumerate(header) if _is_gedcom_form(line)), None)
    if form_start is None:
        return ""
    for line in header[form_start + 1 :]:
        if line.level <= 1:
            return ""
        if line.level == 2 and line.tag == "VERS":
            return line.value.strip()
    return ""


def _is_gedcom_form(line: GedcomLine) -> bool:
    return line.level == 1 and line.tag == "GEDC"


def _build_records(lines: Iterable[GedcomLine], rules: _TextRules) -> tuple[GedcomNode, ...]:
    builder = _RecordBuilder(rules)
    for line in lines:
        builder.add(line)
    builder.close()
    return builder.records()


class _RecordBuilder:
    def __init__(self, rules: _TextRules) -> None:
        self._rules = rules
        self._records: list[GedcomNode] = []
        self._open_lines: list[_OpenLine] = []

    def add(self, line: GedcomLine) -> None:
        self._close_down_to(line.level)
        self._open_lines.append(_OpenLine(line))

    def close(self) -> None:
        self._close_down_to(0)

    def records(self) -> tuple[GedcomNode, ...]:
        return tuple(self._records)

    def _close_down_to(self, level: int) -> None:
        while self._open_lines and self._open_lines[-1].line.level >= level:
            node = self._open_lines.pop().node(self._rules)
            if not self._open_lines:
                self._records.append(node)
            elif node.tag in self._rules.continuation_tags:
                self._open_lines[-1].continue_with(node)
            else:
                self._open_lines[-1].add_child(node)


@dataclass(slots=True)
class _OpenLine:
    line: GedcomLine
    _children: list[GedcomNode] = field(init=False, default_factory=list)
    _continued: list[str] = field(init=False, default_factory=list)
    _room: int = field(init=False, default=MAX_VALUE_CHARACTERS)

    def add_child(self, child: GedcomNode) -> None:
        self._children.append(child)

    def continue_with(self, continuation: GedcomNode) -> None:
        text = _continued_text(continuation)[: self._room]
        self._continued.append(text)
        self._room -= len(text)

    def node(self, rules: _TextRules) -> GedcomNode:
        value = rules.unescape(self.line.value)[:MAX_VALUE_CHARACTERS]
        if self._continued:
            value = (value + "".join(self._continued))[:MAX_VALUE_CHARACTERS]
        return GedcomNode(
            line_number=self.line.number,
            xref=self.line.xref,
            tag=self.line.tag,
            value=value,
            pointer=_pointer_in(self.line.value),
            children=tuple(self._children),
        )


def _pointer_in(value: str) -> str | None:
    return value if value.startswith("@") and _POINTER.fullmatch(value) is not None else None


def _continued_text(continuation: GedcomNode) -> str:
    return ("\n" if continuation.tag == "CONT" else "") + continuation.value


def _unescape_leading_at_sign(value: str) -> str:
    return value[1:] if value.startswith("@@") else value


_RULES_BY_VERSION = {
    GedcomVersion.GEDCOM_551: _TextRules(
        continuation_tags=frozenset({"CONC", "CONT"}), unescape=methodcaller("replace", "@@", "@")
    ),
    GedcomVersion.GEDCOM_7: _TextRules(
        continuation_tags=frozenset({"CONT"}), unescape=_unescape_leading_at_sign
    ),
}
