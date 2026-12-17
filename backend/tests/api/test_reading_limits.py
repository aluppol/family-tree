from collections.abc import Callable
from dataclasses import dataclass

import pytest
from rest_framework.test import APIClient

from family_tree.domain.allowances import GUEST_ALLOWANCE, MEMBER_ALLOWANCE
from family_tree.domain.interchange import ReadingLimits
from tests.adapters.gedcom.builders import gedcom_bytes, gedzip_bytes
from tests.api.builders import error_code, error_message, guest, upload
from tests.conftest import ClientFactory

HEADER = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8"
MEGABYTE = 1024 * 1024
PATHS = ["/api/gedcom/preview/", "/api/gedcom/import/"]


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadingRole:
    signed_in_client: Callable[[ClientFactory], APIClient]
    limits: ReadingLimits


@dataclass(frozen=True, slots=True, kw_only=True)
class RefusedFile:
    gedcom_of: Callable[[ReadingLimits], bytes]
    code: str


ROLES: dict[str, ReadingRole] = {
    "guest": ReadingRole(
        signed_in_client=lambda client_for: guest(client_for, "visit-1"),
        limits=GUEST_ALLOWANCE.reading_limits(),
    ),
    "member": ReadingRole(
        signed_in_client=lambda client_for: client_for("member-one"), limits=MEMBER_ALLOWANCE.reading_limits()
    ),
}


def too_many_lines(limits: ReadingLimits) -> bytes:
    return gedcom_bytes(HEADER, *["0 X"] * limits.most_upload_lines)


def too_many_people(limits: ReadingLimits) -> bytes:
    return gedcom_bytes(
        HEADER, *(f"0 @I{number}@ INDI" for number in range(limits.people_ceiling + 1)), "0 TRLR"
    )


def line_too_long(_limits: ReadingLimits) -> bytes:
    return gedcom_bytes(HEADER, "1 NOTE " + "x" * MEGABYTE, "0 TRLR")


REFUSALS: dict[str, RefusedFile] = {
    "too many lines": RefusedFile(gedcom_of=too_many_lines, code="gedcom.too_many_lines"),
    "too many people": RefusedFile(gedcom_of=too_many_people, code="gedcom.too_large"),
    "a line too long": RefusedFile(gedcom_of=line_too_long, code="gedcom.line_too_long"),
}


@pytest.mark.parametrize("wrapping", ["plain", "gedzip"])
@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("refusal", REFUSALS)
@pytest.mark.parametrize("role", ROLES)
def test_a_file_past_the_reading_limits_of_the_role_is_refused(
    client_for: ClientFactory, role: str, refusal: str, path: str, wrapping: str
) -> None:
    reading_role = ROLES[role]
    refused_file = REFUSALS[refusal]
    gedcom = refused_file.gedcom_of(reading_role.limits)
    payload = gedzip_bytes(gedcom, {}) if wrapping == "gedzip" else gedcom
    file_name = "family.gdz" if wrapping == "gedzip" else "family.ged"
    response = upload(reading_role.signed_in_client(client_for), path, payload, file_name)
    assert (response.status_code, error_code(response)) == (400, refused_file.code)


@pytest.mark.parametrize("path", PATHS)
def test_a_small_gedzip_that_unpacks_past_a_guests_largest_file_is_refused(
    client_for: ClientFactory, path: str
) -> None:
    gedcom = gedcom_bytes(HEADER, "1 NOTE start", *["2 CONC " + "x" * 1_000] * 2_100, "0 TRLR")
    response = upload(guest(client_for, "visit-1"), path, gedzip_bytes(gedcom, {}), "family.gdz")
    expected = (400, "gedcom.too_large", "The gedcom.ged in the GEDZIP file is larger than 2 MB.")
    assert (response.status_code, error_code(response), error_message(response)) == expected


def test_the_same_gedzip_is_read_for_a_member(member: APIClient) -> None:
    gedcom = gedcom_bytes(HEADER, "1 NOTE start", *["2 CONC " + "x" * 1_000] * 2_100, "0 TRLR")
    response = upload(member, "/api/gedcom/preview/", gedzip_bytes(gedcom, {}), "family.gdz")
    assert (response.status_code, response.json()["people_count"]) == (200, 0)


def test_the_report_counts_every_skipped_record_and_lists_the_first_two_hundred(member: APIClient) -> None:
    notes = (f"1 NOTE @N{number}@" for number in range(250))
    payload = gedcom_bytes(HEADER, "0 @I1@ INDI", "1 NAME Reader /Test/", *notes, "0 TRLR")
    report = upload(member, "/api/gedcom/preview/", payload).json()
    reasons = [record["reason"] for record in report["skipped"]]
    actual = (len(reasons), reasons[0], reasons[-1], report["skipped_count"])
    assert actual == (200, broken_note_reason(0), broken_note_reason(199), 250)


def broken_note_reason(number: int) -> str:
    return f"@N{number}@ does not point to a note in this file, so the link is skipped."
