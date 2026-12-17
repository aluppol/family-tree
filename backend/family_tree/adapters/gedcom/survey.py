from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass

from family_tree.adapters.gedcom.nodes import GedcomNode
from family_tree.adapters.gedcom.vocabulary import describe_omission
from family_tree.domain.interchange import MAX_LISTED_SKIPS, SkippedRecord, SkippedRecords

_FILE_METADATA_TAGS = frozenset({"HEAD", "TRLR", "SUBM", "SUBN"})
_IGNORED_TAGS = frozenset({"PHRASE", "SUBM", "CHAN", "CREA"})


@dataclass(frozen=True, slots=True)
class Supported:
    tag: str
    children: tuple["Supported", ...] = ()
    applies_to: Callable[[GedcomNode], bool] | None = None


def survey_unsupported(records: Sequence[GedcomNode], schema: Sequence[Supported]) -> SkippedRecords:
    content = (record for record in records if record.tag not in _FILE_METADATA_TAGS)
    return _skipped_paths(_unsupported_paths(content, schema, ""))


def _skipped_paths(paths: Iterable[str]) -> SkippedRecords:
    occurrence_count_by_listed_path: Counter[str] = Counter()
    unlisted_paths: set[str] = set()
    for path in paths:
        if path in occurrence_count_by_listed_path or len(occurrence_count_by_listed_path) < MAX_LISTED_SKIPS:
            occurrence_count_by_listed_path[path] += 1
        else:
            unlisted_paths.add(path)
    listed = tuple(
        SkippedRecord(location=path, reason=describe_omission(path, count))
        for path, count in occurrence_count_by_listed_path.items()
    )
    return SkippedRecords(listed=listed, unlisted_count=len(unlisted_paths))


def _unsupported_paths(
    nodes: Iterable[GedcomNode], schema: Sequence[Supported], parent_path: str
) -> Iterator[str]:
    for node in nodes:
        entry = _supporting_entry(schema, node)
        if entry is None and node.tag not in _IGNORED_TAGS:
            yield _path(parent_path, node.tag)
        elif entry is not None and node.children:
            yield from _unsupported_paths(node.children, entry.children, _path(parent_path, node.tag))


def _supporting_entry(schema: Sequence[Supported], node: GedcomNode) -> Supported | None:
    for entry in schema:
        if entry.tag == node.tag and (entry.applies_to is None or entry.applies_to(node)):
            return entry
    return None


def _path(parent_path: str, tag: str) -> str:
    return f"{parent_path}.{tag}" if parent_path else tag
