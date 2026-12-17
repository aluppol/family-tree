import math
import sys
import time
import tracemalloc
from collections.abc import Callable

import pytest

from family_tree.adapters.gedcom.reader import GedcomReader
from family_tree.domain.allowances import ADMINISTRATOR_ALLOWANCE, GUEST_ALLOWANCE, MEMBER_ALLOWANCE
from family_tree.domain.errors import InvalidInput
from family_tree.domain.import_vetting import vet_document
from family_tree.domain.interchange import ReadingLimits
from tests.adapters.gedcom.builders import gedcom_bytes, gedzip_bytes

type Shape = Callable[[ReadingLimits], bytes]

HEADER = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8"
MEGABYTE = 1024 * 1024
ROOM = 64
ROLES = {
    "guest": GUEST_ALLOWANCE.reading_limits(),
    "member": MEMBER_ALLOWANCE.reading_limits(),
    "administrator": ADMINISTRATOR_ALLOWANCE.reading_limits(),
}
CPU_SECONDS_PER_ALLOWED_LINE = 0.0002
MEMORY_CEILING_FACTOR = 1.5
SMALLEST_MEMORY_CEILING_MEGABYTES = 4
LARGEST_MEMORY_CEILING_MEGABYTES = 200
EVERY_SHAPE_ROLES = ("guest", "member")
ADMINISTRATOR = "administrator"
ADMINISTRATOR_WORST_MEMORY_SHAPE = "distinct unsupported tags"
ADMINISTRATOR_WORST_CPU_SHAPE = "crossed chains"

pytestmark = pytest.mark.skipif(
    sys.gettrace() is not None, reason="Costs are meaningless while a tracer such as coverage is running."
)


def line_flood(limits: ReadingLimits) -> bytes:
    return gedcom_bytes(HEADER, *["0 X"] * (limits.most_upload_lines - ROOM))


def header_flood(limits: ReadingLimits) -> bytes:
    return gedcom_bytes("0 HEAD", *["1 X"] * (limits.most_upload_lines - ROOM))


def lines_past_the_limit(limits: ReadingLimits) -> bytes:
    return gedcom_bytes(HEADER, *["0 X"] * (limits.largest_upload_bytes // 4 - ROOM))


def zipped_lines_past_the_limit(limits: ReadingLimits) -> bytes:
    return gedzip_bytes(lines_past_the_limit(limits), {})


def longest_lines_with_an_emoji(limits: ReadingLimits) -> bytes:
    note = "1 NOTE \U0001f600" + "a" * (MEGABYTE - 32)
    return gedcom_bytes(HEADER, "0 @I1@ INDI", *[note] * (limits.largest_upload_bytes // MEGABYTE - 1))


def short_lines_with_an_emoji(limits: ReadingLimits) -> bytes:
    note = "1 NOTE \U0001f600" + "a" * 240
    count = min(limits.largest_upload_bytes // 256, limits.most_upload_lines) - ROOM
    return gedcom_bytes(HEADER, "0 @I1@ INDI", *[note] * count)


def continued_note_with_an_emoji(limits: ReadingLimits) -> bytes:
    piece = "2 CONC \U0001f600" + "a" * 240
    count = min(limits.largest_upload_bytes // 256, limits.most_upload_lines) - ROOM
    return gedcom_bytes(HEADER, "0 @I1@ INDI", "1 NOTE start", *[piece] * count)


def broken_references(limits: ReadingLimits) -> bytes:
    return gedcom_bytes(
        HEADER, "0 @I1@ INDI", *(f"1 NOTE @N{n}@" for n in range(limits.most_upload_lines - ROOM))
    )


def repeated_identifiers(limits: ReadingLimits) -> bytes:
    return gedcom_bytes(HEADER, *["0 @F1@ FAM"] * (limits.most_upload_lines - ROOM))


def distinct_unsupported_tags(limits: ReadingLimits) -> bytes:
    return gedcom_bytes(HEADER, *(f"0 @X{n}@ T{n}" for n in range(limits.most_upload_lines - ROOM)))


def shared_notes(limits: ReadingLimits) -> bytes:
    people = (f"0 @I{n}@ INDI\n1 NOTE @N1@\n1 NOTE @N1@" for n in range(limits.people_ceiling))
    return gedcom_bytes(HEADER, "0 @N1@ NOTE " + "n" * (MEGABYTE - 64), *people)


def one_note_used_a_thousand_times(_limits: ReadingLimits) -> bytes:
    references = ["1 NOTE @N1@"] * 1_000
    return gedcom_bytes(HEADER, "0 @N1@ NOTE " + "n" * (MEGABYTE - 64), "0 @I1@ INDI", *references)


def family_cross_product(limits: ReadingLimits) -> bytes:
    partner_count = limits.people_ceiling // 2
    partners = [f"0 @P{n}@ INDI" for n in range(partner_count)]
    children = [f"0 @C{n}@ INDI" for n in range(limits.people_ceiling - partner_count)]
    family_lines = (limits.most_upload_lines - len(partners) - len(children)) // 2 - ROOM
    husbands = (f"1 HUSB @P{n % partner_count}@" for n in range(family_lines))
    members = (f"1 CHIL @C{n % len(children)}@" for n in range(family_lines))
    return gedcom_bytes(HEADER, *partners, *children, "0 @F1@ FAM", *husbands, *members)


def child_in_every_family(limits: ReadingLimits) -> bytes:
    families = (limits.most_upload_lines - ROOM) // 4
    child = ["0 @C@ INDI", *(f"1 FAMC @F{n}@" for n in range(families))]
    unions = (f"0 @F{n}@ FAM\n1 HUSB @P@\n1 CHIL @C@" for n in range(families))
    return gedcom_bytes(HEADER, *child, "0 @P@ INDI", *unions)


def crossed_chains(limits: ReadingLimits) -> bytes:
    length = limits.people_ceiling // 2
    people = [f"0 @{side}{n}@ INDI" for side in "AB" for n in range(length)]
    chains = [
        f"0 @{side}F{n}@ FAM\n1 HUSB @{side}{n}@\n1 CHIL @{side}{n + 1}@"
        for side in "AB"
        for n in range(length - 1)
    ]
    crossings = (limits.most_upload_lines - 2 * len(people) - 6 * length) // 3
    bridges = (
        f"0 @X{n}@ FAM\n1 HUSB @A{length - 1 - n % length}@\n1 CHIL @B{n % length}@" for n in range(crossings)
    )
    return gedcom_bytes(HEADER, *people, *chains, *bridges)


SHAPES: dict[str, Shape] = {
    "line flood": line_flood,
    "header flood": header_flood,
    "lines past the limit": lines_past_the_limit,
    "zipped lines past the limit": zipped_lines_past_the_limit,
    "longest lines with an emoji": longest_lines_with_an_emoji,
    "short lines with an emoji": short_lines_with_an_emoji,
    "continued note with an emoji": continued_note_with_an_emoji,
    "broken references": broken_references,
    "repeated identifiers": repeated_identifiers,
    "distinct unsupported tags": distinct_unsupported_tags,
    "shared notes": shared_notes,
    "one note used a thousand times": one_note_used_a_thousand_times,
    "family cross product": family_cross_product,
    "child in every family": child_in_every_family,
    "crossed chains": crossed_chains,
}


MEASURED_PEAK_MEGABYTES: dict[str, dict[str, float]] = {
    "line flood": {"guest": 6.0, "member": 23.7},
    "header flood": {"guest": 9.8, "member": 38.9},
    "lines past the limit": {"guest": 0.0, "member": 0.0},
    "zipped lines past the limit": {"guest": 7.4, "member": 49.4},
    "longest lines with an emoji": {"guest": 8.0, "member": 14.7},
    "short lines with an emoji": {"guest": 9.0, "member": 89.7},
    "continued note with an emoji": {"guest": 0.2, "member": 0.8},
    "broken references": {"guest": 10.1, "member": 40.6},
    "repeated identifiers": {"guest": 8.1, "member": 32.4},
    "distinct unsupported tags": {"guest": 16.3, "member": 67.3, "administrator": 155.2},
    "shared notes": {"guest": 2.3, "member": 20.6},
    "one note used a thousand times": {"guest": 2.0, "member": 2.0},
    "family cross product": {"guest": 6.0, "member": 23.8},
    "child in every family": {"guest": 11.0, "member": 46.1},
    "crossed chains": {"guest": 10.3, "member": 41.0},
}

GUEST_AND_MEMBER_CASES = [
    pytest.param(shape, role, id=f"{shape}-{role}") for role in EVERY_SHAPE_ROLES for shape in SHAPES
]
MEMORY_CASES = [
    *GUEST_AND_MEMBER_CASES,
    pytest.param(
        ADMINISTRATOR_WORST_MEMORY_SHAPE,
        ADMINISTRATOR,
        id=f"{ADMINISTRATOR_WORST_MEMORY_SHAPE}-{ADMINISTRATOR}",
    ),
]
TIME_CASES = [
    *GUEST_AND_MEMBER_CASES,
    pytest.param(
        ADMINISTRATOR_WORST_CPU_SHAPE, ADMINISTRATOR, id=f"{ADMINISTRATOR_WORST_CPU_SHAPE}-{ADMINISTRATOR}"
    ),
]


@pytest.mark.parametrize(("shape", "role"), MEMORY_CASES)
def test_reading_and_vetting_a_file_stays_within_the_memory_ceiling(shape: str, role: str) -> None:
    payload = SHAPES[shape](ROLES[role])
    assert peak_megabytes(lambda: read_and_vet(payload, ROLES[role])) <= memory_ceiling_megabytes(shape, role)


@pytest.mark.parametrize(("shape", "role"), TIME_CASES)
def test_reading_and_vetting_a_file_stays_within_the_time_ceiling(shape: str, role: str) -> None:
    payload = SHAPES[shape](ROLES[role])
    assert cpu_seconds(lambda: read_and_vet(payload, ROLES[role])) <= cpu_ceiling_seconds(role)


def memory_ceiling_megabytes(shape: str, role: str) -> int:
    ceiling = math.ceil(MEASURED_PEAK_MEGABYTES[shape][role] * MEMORY_CEILING_FACTOR)
    return min(max(ceiling, SMALLEST_MEMORY_CEILING_MEGABYTES), LARGEST_MEMORY_CEILING_MEGABYTES)


def cpu_ceiling_seconds(role: str) -> float:
    return ROLES[role].most_upload_lines * CPU_SECONDS_PER_ALLOWED_LINE


def read_and_vet(payload: bytes, limits: ReadingLimits) -> None:
    try:
        vet_document(GedcomReader().read(payload, limits))
    except InvalidInput:
        return


def peak_megabytes(action: Callable[[], None]) -> float:
    tracemalloc.start()
    try:
        action()
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    return peak / MEGABYTE


def cpu_seconds(action: Callable[[], None]) -> float:
    started = time.process_time()
    action()
    return time.process_time() - started
