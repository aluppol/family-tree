from collections.abc import Callable
from dataclasses import dataclass

import pytest
from rest_framework.test import APIClient

from family_tree.domain.allowances import GUEST_ALLOWANCE, MEMBER_ALLOWANCE
from family_tree.domain.interchange import ReadingLimits
from tests.adapters.gedcom.builders import gedcom_bytes, gedzip_bytes
from tests.api.builders import error_code, error_message, guest, join_tree, upload
from tests.conftest import ClientFactory, start_family_tree, tree_id_of_guest

HEADER = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8"
MEGABYTE = 1024 * 1024
PATHS = ["gedcom/preview/", "gedcom/import/"]


@dataclass(frozen=True, slots=True, kw_only=True)
class RefusedFile:
    gedcom_of: Callable[[ReadingLimits], bytes]
    code: str


def sandbox_of_a_guest(client_for: ClientFactory) -> tuple[APIClient, int]:
    visitor = guest(client_for, "visit-1")
    return visitor, tree_id_of_guest(visitor)


def tree_of_a_member(client_for: ClientFactory) -> tuple[APIClient, int]:
    member = client_for("member-one")
    return member, start_family_tree(member, "Member's tree")


def tree_of_an_administrator(client_for: ClientFactory) -> tuple[APIClient, int]:
    administrator = client_for("administrator-one", roles=("USER", "ADMIN"))
    return administrator, start_family_tree(administrator, "Administrator's tree")


def tree_an_administrator_shares_with_a_member(client_for: ClientFactory) -> tuple[APIClient, int]:
    administrator, tree_id = tree_of_an_administrator(client_for)
    join_tree(administrator, client_for("member-one"), tree_id)
    return administrator, tree_id


SIGNED_IN_TREES: dict[str, Callable[[ClientFactory], tuple[APIClient, int]]] = {
    "a sandbox": sandbox_of_a_guest,
    "a member's tree": tree_of_a_member,
    "an administrator's own tree": tree_of_an_administrator,
    "a tree an administrator shares with a member": tree_an_administrator_shares_with_a_member,
}
READING_LIMITS_BY_TREE: dict[str, ReadingLimits] = {
    "a sandbox": GUEST_ALLOWANCE.reading_limits(),
    "a member's tree": MEMBER_ALLOWANCE.reading_limits(),
    "a tree an administrator shares with a member": MEMBER_ALLOWANCE.reading_limits(),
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
@pytest.mark.parametrize("tree", READING_LIMITS_BY_TREE)
def test_a_file_past_the_reading_limits_of_the_tree_is_refused(
    client_for: ClientFactory, tree: str, refusal: str, path: str, wrapping: str
) -> None:
    refused_file = REFUSALS[refusal]
    gedcom = refused_file.gedcom_of(READING_LIMITS_BY_TREE[tree])
    payload = gedzip_bytes(gedcom, {}) if wrapping == "gedzip" else gedcom
    file_name = "family.gdz" if wrapping == "gedzip" else "family.ged"
    client, tree_id = SIGNED_IN_TREES[tree](client_for)
    response = upload(client, f"/api/trees/{tree_id}/{path}", payload, file_name)
    assert (response.status_code, error_code(response)) == (400, refused_file.code)


@pytest.mark.parametrize(
    ("tree", "status"),
    [
        ("a member's tree", 400),
        ("a tree an administrator shares with a member", 400),
        ("an administrator's own tree", 200),
    ],
)
def test_more_people_than_a_member_may_hold_are_read_only_into_a_tree_of_administrators_only(
    client_for: ClientFactory, tree: str, status: int
) -> None:
    client, tree_id = SIGNED_IN_TREES[tree](client_for)
    payload = too_many_people(MEMBER_ALLOWANCE.reading_limits())
    assert upload(client, f"/api/trees/{tree_id}/gedcom/preview/", payload).status_code == status


@pytest.mark.parametrize("path", PATHS)
def test_a_small_gedzip_that_unpacks_past_a_guests_largest_file_is_refused(
    client_for: ClientFactory, path: str
) -> None:
    gedcom = gedcom_bytes(HEADER, "1 NOTE start", *["2 CONC " + "x" * 1_000] * 2_100, "0 TRLR")
    visitor, tree_id = sandbox_of_a_guest(client_for)
    response = upload(visitor, f"/api/trees/{tree_id}/{path}", gedzip_bytes(gedcom, {}), "family.gdz")
    expected = (400, "gedcom.too_large", "The gedcom.ged in the GEDZIP file is larger than 2 MB.")
    assert (response.status_code, error_code(response), error_message(response)) == expected


def test_the_same_gedzip_is_read_for_a_member(member: APIClient, member_tree_id: int) -> None:
    gedcom = gedcom_bytes(HEADER, "1 NOTE start", *["2 CONC " + "x" * 1_000] * 2_100, "0 TRLR")
    response = upload(
        member, f"/api/trees/{member_tree_id}/gedcom/preview/", gedzip_bytes(gedcom, {}), "family.gdz"
    )
    assert (response.status_code, response.json()["people_count"]) == (200, 0)


def test_the_report_counts_every_skipped_record_and_lists_the_first_two_hundred(
    member: APIClient, member_tree_id: int
) -> None:
    notes = (f"1 NOTE @N{number}@" for number in range(250))
    payload = gedcom_bytes(HEADER, "0 @I1@ INDI", "1 NAME Reader /Test/", *notes, "0 TRLR")
    report = upload(member, f"/api/trees/{member_tree_id}/gedcom/preview/", payload).json()
    reasons = [record["reason"] for record in report["skipped"]]
    actual = (len(reasons), reasons[0], reasons[-1], report["skipped_count"])
    assert actual == (200, broken_note_reason(0), broken_note_reason(199), 250)


def broken_note_reason(number: int) -> str:
    return f"@N{number}@ does not point to a note in this file, so the link is skipped."
