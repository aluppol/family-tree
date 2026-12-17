import re
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from family_tree.adapters.gedcom.errors import unreadable

_LINE = re.compile(
    r"[ \t]*(?P<level>\d{1,2})[ \t]+(?:(?P<xref>@[^@\s]+@)[ \t]+)?(?P<tag>[A-Za-z0-9_]+)(?: (?P<value>.*))?"
)
_PREVIEW_LENGTH = 40
_LONGEST_INTERNED_POINTER = 24


@dataclass(frozen=True, slots=True, kw_only=True)
class GedcomLine:
    number: int
    level: int
    xref: str | None
    tag: str
    value: str


def parse_lines(texts: Iterable[str]) -> Iterator[GedcomLine]:
    lines = _content_lines(texts)
    previous = next(lines, None)
    if previous is None:
        raise unreadable("Line 1 must be '0 HEAD': a GEDCOM file starts with its header.")
    _require_header_first(previous)
    yield previous
    for line in lines:
        _require_consecutive_level(previous, line)
        previous = line
        yield line


def _content_lines(texts: Iterable[str]) -> Iterator[GedcomLine]:
    for number, content in enumerate(texts, start=1):
        if content and not content.isspace():
            yield _parse_line(number, content)


def _parse_line(number: int, content: str) -> GedcomLine:
    match = _LINE.fullmatch(content)
    if match is None:
        raise unreadable(f"Line {number} is not a GEDCOM line: '{content[:_PREVIEW_LENGTH]}'.")
    return GedcomLine(
        number=number,
        level=int(match["level"]),
        xref=match["xref"],
        tag=sys.intern(match["tag"].upper()),
        value=_interned_if_pointer(match["value"] or ""),
    )


def _interned_if_pointer(value: str) -> str:
    return sys.intern(value) if len(value) <= _LONGEST_INTERNED_POINTER and value.startswith("@") else value


def _require_header_first(line: GedcomLine) -> None:
    if line.level != 0 or line.tag != "HEAD":
        raise unreadable(f"Line {line.number} must be '0 HEAD': a GEDCOM file starts with its header.")


def _require_consecutive_level(previous: GedcomLine, line: GedcomLine) -> None:
    if line.level > previous.level + 1:
        raise unreadable(f"Line {line.number} jumps from level {previous.level} to level {line.level}.")
