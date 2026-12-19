from collections.abc import Iterator, Mapping

from family_tree.adapters.gedcom.continuation import LINE_TERMINATOR, TextLines
from family_tree.adapters.gedcom.export_dialect import ExportDialect
from family_tree.adapters.gedcom.export_records import MediaFile, export_records
from family_tree.adapters.gedcom.family_plan import plan_families
from family_tree.adapters.gedcom.structures import Structure
from family_tree.domain.identifiers import PersonId
from family_tree.domain.ports import ExportedTree


def render_gedcom(
    tree: ExportedTree, dialect: ExportDialect, media_files: Mapping[PersonId, MediaFile]
) -> Iterator[bytes]:
    families = plan_families(tree.relationships(), tree.sex_by_person_id())
    yield dialect.preamble.encode("utf-8")
    for record in export_records(tree, families, dialect, media_files):
        yield _record_bytes(record, dialect.text_lines)


def _record_bytes(record: Structure, text_lines: TextLines) -> bytes:
    lines = _structure_lines(record, 0, text_lines)
    return "".join(f"{line}{LINE_TERMINATOR}" for line in lines).encode("utf-8")


def _structure_lines(structure: Structure, level: int, text_lines: TextLines) -> list[str]:
    head = " ".join(part for part in (str(level), structure.xref, structure.tag) if part)
    own_lines = (
        [f"{head} {structure.pointer}"] if structure.pointer else text_lines(head, level + 1, structure.text)
    )
    return own_lines + [
        line for child in structure.children for line in _structure_lines(child, level + 1, text_lines)
    ]
