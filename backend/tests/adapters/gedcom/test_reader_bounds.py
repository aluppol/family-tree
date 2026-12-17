from dataclasses import dataclass

import pytest

from family_tree.adapters.gedcom.reader import GedcomReader
from family_tree.domain.allowances import GUEST_ALLOWANCE, MEMBER_ALLOWANCE
from family_tree.domain.errors import InvalidInput
from family_tree.domain.interchange import MAX_LISTED_SKIPS, InterchangeDocument, ReadingLimits
from tests.adapters.gedcom.builders import gedcom_bytes, gedzip_bytes, jpeg_bytes


@dataclass(frozen=True, slots=True, kw_only=True)
class Refusal:
    code: str
    message: str


HEADER = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8"
MEGABYTE = 1024 * 1024
GUEST = GUEST_ALLOWANCE.reading_limits()
MEMBER = MEMBER_ALLOWANCE.reading_limits()


@pytest.mark.parametrize("limits", [GUEST, MEMBER], ids=["guest", "member"])
def test_a_file_with_more_lines_than_the_role_reads_is_refused_before_any_line_is_parsed(
    limits: ReadingLimits,
) -> None:
    payload = gedcom_bytes(HEADER, *["0 X"] * limits.most_upload_lines, "this is not a GEDCOM line")
    lines = payload.count(b"\n") + 1
    expected = f"The file has {lines:,} lines; at most {limits.most_upload_lines:,} can be read at once."
    assert refusal_of(payload, limits) == Refusal(code="gedcom.too_many_lines", message=expected)


@pytest.mark.parametrize("limits", [GUEST, MEMBER], ids=["guest", "member"])
def test_a_file_with_more_people_than_the_role_holds_is_refused(limits: ReadingLimits) -> None:
    people = (f"0 @I{number}@ INDI" for number in range(limits.people_ceiling + 1))
    most = f"{limits.people_ceiling:,}"
    expected = f"The file has more than {most} people; at most {most} can be imported at once."
    assert refusal_of(gedcom_bytes(HEADER, *people, "0 TRLR"), limits) == Refusal(
        code="gedcom.too_large", message=expected
    )


def test_the_gedcom_inside_a_gedzip_is_held_to_the_largest_file_of_the_role() -> None:
    gedcom = gedcom_bytes(HEADER, "1 NOTE " + "x" * 1_000, *["2 CONC " + "x" * 1_000] * 2_100, "0 TRLR")
    archive = gedzip_bytes(gedcom, {})
    assert (len(archive) < GUEST.largest_upload_bytes, len(gedcom) > GUEST.largest_upload_bytes) == (
        True,
        True,
    )
    expected = Refusal(
        code="gedcom.too_large", message="The gedcom.ged in the GEDZIP file is larger than 2 MB."
    )
    assert refusal_of(archive, GUEST) == expected


def test_photos_read_from_a_gedzip_are_held_to_twice_the_largest_file_of_the_role() -> None:
    photo = jpeg_bytes() + b"\x00" * (2 * MEGABYTE - len(jpeg_bytes()))
    people = [f"0 @I{number}@ INDI\n1 OBJE\n2 FILE media/{number}.jpg" for number in range(1, 4)]
    archive = gedzip_bytes(
        gedcom_bytes(HEADER, *people, "0 TRLR"), {f"media/{n}.jpg": photo for n in range(1, 4)}
    )
    expected = Refusal(
        code="gedcom.too_large",
        message="The family tree and photos in the GEDZIP file add up to more than 4 MB.",
    )
    assert refusal_of(archive, GUEST) == expected


def test_notes_are_left_out_once_the_file_has_used_its_share_of_text() -> None:
    people = (f"0 @I{number}@ INDI\n1 NAME Reader /Test/\n1 NOTE @N1@" for number in range(300))
    payload = gedcom_bytes(HEADER, "0 @N1@ NOTE " + "n" * 10_000, *people, "0 TRLR")
    document = GedcomReader().read(payload, GUEST)
    with_notes = sum(1 for person in document.people if person.profile.biography)
    assert (with_notes, document.skipped.count()) == (209, 91)
    assert document.skipped.listed[0].reason == (
        "The notes are left out: the notes of this file add up to more than 2,097,152 characters."
    )


def test_unsupported_records_past_the_listed_number_are_counted() -> None:
    payload = gedcom_bytes(HEADER, *(f"0 @X{number}@ TAG{number}" for number in range(300)), "0 TRLR")
    document = GedcomReader().read(payload, GUEST)
    assert (len(document.skipped.listed), document.skipped.unlisted_count) == (MAX_LISTED_SKIPS, 100)


def test_unsupported_records_past_the_listed_number_are_counted_once_per_distinct_tag() -> None:
    records = (f"0 @X{number}_{copy}@ TAG{number}" for number in range(250) for copy in range(10))
    document = GedcomReader().read(gedcom_bytes(HEADER, *records, "0 TRLR"), MEMBER)
    listed = document.skipped.listed
    actual = (
        len(listed),
        document.skipped.count(),
        listed[0].location,
        listed[-1].location,
        listed[0].reason,
    )
    assert actual == (MAX_LISTED_SKIPS, 250, "TAG0", "TAG199", "10 TAG0 entries are not imported.")


def test_skipped_records_past_the_listed_number_are_counted() -> None:
    notes = (f"1 NOTE @N{number}@" for number in range(250))
    payload = gedcom_bytes(HEADER, "0 @I1@ INDI", "1 NAME Reader /Test/", *notes, "0 TRLR")
    document = GedcomReader().read(payload, GUEST)
    assert (len(document.skipped.listed), document.skipped.unlisted_count) == (MAX_LISTED_SKIPS, 50)


def test_a_family_links_at_most_one_hundred_children() -> None:
    children = [f"0 @C{number}@ INDI\n1 NAME Child /Test/" for number in range(150)]
    family = ["0 @F1@ FAM", "1 HUSB @P1@", "1 WIFE @P2@", *(f"1 CHIL @C{number}@" for number in range(150))]
    parents = ["0 @P1@ INDI\n1 NAME Father /Test/", "0 @P2@ INDI\n1 NAME Mother /Test/"]
    document = GedcomReader().read(gedcom_bytes(HEADER, *parents, *children, *family, "0 TRLR"), GUEST)
    reasons = [record.reason for record in document.skipped.listed]
    assert len(document.parent_links) == 200
    assert reasons == ["The family lists 150 children; only the first 100 are imported."]


def refusal_of(payload: bytes, limits: ReadingLimits) -> Refusal:
    with pytest.raises(InvalidInput) as raised:
        read(payload, limits)
    return Refusal(code=raised.value.code, message=raised.value.message)


def read(payload: bytes, limits: ReadingLimits) -> InterchangeDocument:
    return GedcomReader().read(payload, limits)
