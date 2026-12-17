from collections.abc import Iterable, Iterator

from family_tree.adapters.gedcom.decoding import encoded_text
from family_tree.adapters.gedcom.errors import too_large, too_many_lines
from family_tree.adapters.gedcom.lines import GedcomLine, parse_lines
from family_tree.adapters.gedcom.nodes import GedcomFile
from family_tree.adapters.gedcom.tree import build_gedcom_file
from family_tree.domain.errors import InvalidInput
from family_tree.domain.interchange import ReadingLimits


def parse_gedcom(encoded: bytes, limits: ReadingLimits) -> GedcomFile:
    text = encoded_text(encoded)
    line_count = text.line_count()
    if line_count > limits.most_upload_lines:
        raise too_many_lines(
            f"The file has {line_count:,} lines; at most {limits.most_upload_lines:,} can be read at once."
        )
    return build_gedcom_file(_within_people_limit(parse_lines(text.lines()), limits.people_ceiling))


def _within_people_limit(lines: Iterable[GedcomLine], people_ceiling: int) -> Iterator[GedcomLine]:
    individual_count = 0
    for line in lines:
        if line.level == 0 and line.tag == "INDI":
            individual_count += 1
        if individual_count > people_ceiling:
            raise _too_many_people(people_ceiling)
        yield line


def _too_many_people(people_ceiling: int) -> InvalidInput:
    ceiling = f"{people_ceiling:,}"
    return too_large(f"The file has more than {ceiling} people; at most {ceiling} can be imported at once.")
