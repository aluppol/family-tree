from typing import Any

import pytest

from family_tree.domain.interchange import (
    MAX_LISTED_SKIPS,
    InterchangeDocument,
    SkippedRecord,
    SkippedRecords,
    skipped_records_of,
)
from family_tree.domain.services.importing import report_of
from tests.contract import ContractCase, assert_matches, case_ids


def _base_input() -> dict[str, Any]:
    return {"earlier_listed": 0, "earlier_unlisted": 0, "later_listed": 1, "later_unlisted": 0}


def _base_expected() -> dict[str, Any]:
    return {"listed": 1, "last_listed": "@L0@", "unlisted": 0}


FOLLOWING_CASES: list[ContractCase] = [
    {"id": "a later record joins a list with room", "input_overrides": {}, "expected_overrides": {}},
    {
        "id": "no later record keeps the list as it is",
        "input_overrides": {"earlier_listed": 1, "later_listed": 0},
        "expected_overrides": {"last_listed": "@E0@"},
    },
    {
        "id": "later records past the room are counted, not listed",
        "input_overrides": {"earlier_listed": MAX_LISTED_SKIPS - 1, "later_listed": 3},
        "expected_overrides": {"listed": MAX_LISTED_SKIPS, "last_listed": "@L0@", "unlisted": 2},
    },
    {
        "id": "a later count with nothing listed is added",
        "input_overrides": {"earlier_listed": 1, "later_listed": 0, "later_unlisted": 3},
        "expected_overrides": {"last_listed": "@E0@", "unlisted": 3},
    },
    {
        "id": "a full list only adds to the count",
        "input_overrides": {
            "earlier_listed": MAX_LISTED_SKIPS,
            "earlier_unlisted": 5,
            "later_listed": 4,
            "later_unlisted": 1,
        },
        "expected_overrides": {"listed": MAX_LISTED_SKIPS, "last_listed": "@E199@", "unlisted": 10},
    },
]


@pytest.mark.parametrize("case", FOLLOWING_CASES, ids=case_ids(FOLLOWING_CASES))
def test_later_skipped_records_fill_the_list_and_the_rest_are_counted(case: ContractCase) -> None:
    given = _base_input() | case["input_overrides"]
    earlier = SkippedRecords(
        listed=records("E", given["earlier_listed"]), unlisted_count=given["earlier_unlisted"]
    )
    later = SkippedRecords(listed=records("L", given["later_listed"]), unlisted_count=given["later_unlisted"])
    joined = earlier.followed_by(later)
    actual = {
        "listed": len(joined.listed),
        "last_listed": joined.listed[-1].location,
        "unlisted": joined.unlisted_count,
    }
    assert_matches(actual, _base_expected() | case["expected_overrides"])


def test_a_stream_of_skipped_records_keeps_the_first_in_order_and_counts_the_rest() -> None:
    skipped = skipped_records_of(iter(records("S", MAX_LISTED_SKIPS + 50)))
    actual = (
        skipped.listed[0].location,
        skipped.listed[-1].location,
        len(skipped.listed),
        skipped.unlisted_count,
    )
    assert actual == ("@S0@", "@S199@", MAX_LISTED_SKIPS, 50)


def test_a_report_lists_the_listed_records_in_order_and_counts_the_unlisted_too() -> None:
    skipped = SkippedRecords(listed=records("R", MAX_LISTED_SKIPS), unlisted_count=10)
    report = report_of(InterchangeDocument(people=(), parent_links=(), partnerships=(), skipped=skipped))
    first = report.skipped[0]
    last = report.skipped[-1]
    actual = (
        first.location,
        first.reason,
        last.location,
        last.reason,
        len(report.skipped),
        report.skipped_count,
    )
    assert actual == ("@R0@", "Reason R0.", "@R199@", "Reason R199.", MAX_LISTED_SKIPS, MAX_LISTED_SKIPS + 10)


def records(prefix: str, count: int) -> tuple[SkippedRecord, ...]:
    return tuple(
        SkippedRecord(location=f"@{prefix}{index}@", reason=f"Reason {prefix}{index}.")
        for index in range(count)
    )
