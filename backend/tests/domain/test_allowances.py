from dataclasses import dataclass
from typing import Any

import pytest

from family_tree.domain.allowances import (
    ADMINISTRATOR_ALLOWANCE,
    GUEST_ALLOWANCE,
    MEGABYTE,
    MEMBER_ALLOWANCE,
    FamilyTreeAllowance,
    ensure_upload_allowed,
    ensure_usage_allowed,
    find_sharing_refusal,
    find_usage_violation,
    usage_of_document,
    usage_with,
)
from family_tree.domain.enums import (
    ParentLinkKind,
    PartnershipKind,
    PhotoType,
    Sex,
    UsageMeasure,
)
from family_tree.domain.errors import InvalidInput, RuleViolation
from family_tree.domain.family_trees import FamilyTree, FamilyTreeName, allowance_of_tree
from family_tree.domain.identifiers import TreeId
from family_tree.domain.interchange import (
    NOTHING_SKIPPED,
    InterchangeDocument,
    InterchangeParentLink,
    InterchangePartnership,
    InterchangePerson,
    ReadingLimits,
)
from family_tree.domain.people import LifeEvent, PersonProfile
from family_tree.domain.photos import Photo
from family_tree.domain.relationships import PartnershipTerms
from tests.contract import ContractCase, assert_matches, case_ids

FULL_SANDBOX_BYTES = 5 * MEGABYTE // 2
FULL_MEMBER_TREE_BYTES = 200 * MEGABYTE
PHOTO = Photo(PhotoType.JPEG, b"\xff\xd8\xff" + bytes(997))
FULL_MEMBER_TREE: dict[str, Any] = {
    "is_sandbox": False,
    "non_administrator_count": 1,
    "people": 2_000,
    "relationships": 10_000,
    "stored_bytes": FULL_MEMBER_TREE_BYTES,
}
HUGE_ADMINISTRATOR_TREE: dict[str, Any] = {
    "is_sandbox": False,
    "non_administrator_count": 0,
    "people": 50_000,
    "relationships": 10**9,
    "stored_bytes": 10**12,
}


def _base_input() -> dict[str, Any]:
    return {
        "is_sandbox": True,
        "non_administrator_count": 0,
        "people": 300,
        "relationships": 1_500,
        "stored_bytes": FULL_SANDBOX_BYTES,
    }


def _base_expected() -> dict[str, Any]:
    return {"code": None, "message": None}


def _refusal(message: str) -> dict[str, Any]:
    return {"code": "family_tree.limit_reached", "message": message}


ALLOWANCE_CASES: list[ContractCase] = [
    {"id": "a guest sandbox filled to every limit", "input_overrides": {}, "expected_overrides": {}},
    {
        "id": "one person too many for a guest",
        "input_overrides": {"people": 301},
        "expected_overrides": _refusal("The demo sandbox holds at most 300 people."),
    },
    {
        "id": "one relationship too many for a guest",
        "input_overrides": {"relationships": 1_501},
        "expected_overrides": _refusal("The demo sandbox holds at most 1,500 parent links and marriages."),
    },
    {
        "id": "one byte too many for a guest",
        "input_overrides": {"stored_bytes": FULL_SANDBOX_BYTES + 1},
        "expected_overrides": _refusal("The demo sandbox holds at most 2.5 MB of family data and photos."),
    },
    {
        "id": "people are reported first when several limits are passed",
        "input_overrides": {"people": 301, "stored_bytes": 4 * MEGABYTE},
        "expected_overrides": _refusal("The demo sandbox holds at most 300 people."),
    },
    {
        "id": "a member tree filled to every limit",
        "input_overrides": FULL_MEMBER_TREE,
        "expected_overrides": {},
    },
    {
        "id": "one person too many for a member",
        "input_overrides": FULL_MEMBER_TREE | {"people": 2_001},
        "expected_overrides": _refusal("A family tree here holds at most 2,000 people."),
    },
    {
        "id": "one relationship too many for a member",
        "input_overrides": FULL_MEMBER_TREE | {"relationships": 10_001},
        "expected_overrides": _refusal("A family tree here holds at most 10,000 parent links and marriages."),
    },
    {
        "id": "one byte too many for a member",
        "input_overrides": FULL_MEMBER_TREE | {"stored_bytes": FULL_MEMBER_TREE_BYTES + 1},
        "expected_overrides": _refusal("A family tree here holds at most 200 MB of family data and photos."),
    },
    {
        "id": "an administrator tree is held only to the people limit",
        "input_overrides": HUGE_ADMINISTRATOR_TREE,
        "expected_overrides": {},
    },
    {
        "id": "one person too many for an administrator",
        "input_overrides": HUGE_ADMINISTRATOR_TREE | {"people": 50_001},
        "expected_overrides": _refusal("A family tree here holds at most 50,000 people."),
    },
    {
        "id": "a tree whose every member has the administrator mark is exempt from the member limits",
        "input_overrides": FULL_MEMBER_TREE | {"non_administrator_count": 0, "people": 2_001},
        "expected_overrides": {},
    },
    {
        "id": "one member without the mark holds a tree to the member limits",
        "input_overrides": HUGE_ADMINISTRATOR_TREE | {"non_administrator_count": 1},
        "expected_overrides": _refusal("A family tree here holds at most 2,000 people."),
    },
]


@pytest.mark.parametrize("case", ALLOWANCE_CASES, ids=case_ids(ALLOWANCE_CASES))
def test_allowance_rules(case: ContractCase) -> None:
    given = _base_input() | case["input_overrides"]
    usage = {measure: given[measure.value] for measure in UsageMeasure}
    tree = FamilyTree(id=TreeId(7), name=FamilyTreeName("Семья Лены"), is_sandbox=given["is_sandbox"])
    violation = find_usage_violation(allowance_of_tree(tree, given["non_administrator_count"]), usage)
    actual = {
        "code": None if violation is None else violation.code,
        "message": None if violation is None else violation.message,
    }
    assert_matches(actual, _base_expected() | case["expected_overrides"])


SHARING_CASES: list[ContractCase] = [
    {"id": "a tree at every member ceiling may be shared", "input_overrides": {}, "expected_overrides": {}},
    {
        "id": "one person over the member ceiling",
        "input_overrides": {"people": 2_001},
        "expected_overrides": {
            "code": "family_tree.too_large_to_share",
            "message": "A shared family tree holds at most 2,000 people; this one holds more, "
            "so it cannot take new members.",
        },
    },
    {
        "id": "one relationship over the member ceiling",
        "input_overrides": {"relationships": 10_001},
        "expected_overrides": {
            "code": "family_tree.too_large_to_share",
            "message": "A shared family tree holds at most 10,000 parent links and marriages; "
            "this one holds more, so it cannot take new members.",
        },
    },
    {
        "id": "one byte over the member ceiling",
        "input_overrides": {"stored_bytes": FULL_MEMBER_TREE_BYTES + 1},
        "expected_overrides": {
            "code": "family_tree.too_large_to_share",
            "message": "A shared family tree holds at most 200 MB of family data and photos; "
            "this one holds more, so it cannot take new members.",
        },
    },
]


@pytest.mark.parametrize("case", SHARING_CASES, ids=case_ids(SHARING_CASES))
def test_a_family_tree_may_be_shared_while_it_holds_no_more_than_the_member_allowance(
    case: ContractCase,
) -> None:
    given = FULL_MEMBER_TREE | case["input_overrides"]
    refusal = find_sharing_refusal({measure: given[measure.value] for measure in UsageMeasure})
    actual = {
        "code": None if refusal is None else refusal.code,
        "message": None if refusal is None else refusal.message,
    }
    assert_matches(actual, _base_expected() | case["expected_overrides"])


def test_ensure_usage_allowed_raises_the_violation() -> None:
    usage = {UsageMeasure.PEOPLE: 2_001, UsageMeasure.RELATIONSHIPS: 0, UsageMeasure.STORED_BYTES: 0}
    with pytest.raises(RuleViolation, match="at most 2,000 people"):
        ensure_usage_allowed(MEMBER_ALLOWANCE, usage)


@pytest.mark.parametrize(
    ("allowance", "message"),
    [
        (GUEST_ALLOWANCE, "The file is larger than 2 MB."),
        (MEMBER_ALLOWANCE, "The file is larger than 20 MB."),
        (ADMINISTRATOR_ALLOWANCE, "The file is larger than 20 MB."),
    ],
)
def test_uploads_larger_than_the_allowance_are_refused(allowance: FamilyTreeAllowance, message: str) -> None:
    ensure_upload_allowed(allowance, allowance.largest_upload_bytes)
    with pytest.raises(InvalidInput) as raised:
        ensure_upload_allowed(allowance, allowance.largest_upload_bytes + 1)
    assert (raised.value.code, raised.value.message) == ("gedcom.too_large", message)


def test_a_document_uses_its_people_relationships_and_photos() -> None:
    assert usage_of_document(two_partners_with_a_child()) == {
        UsageMeasure.PEOPLE: 3,
        UsageMeasure.RELATIONSHIPS: 3,
        UsageMeasure.STORED_BYTES: len(PHOTO.content),
    }


def test_usage_with_an_addition_adds_every_measure_of_the_usage() -> None:
    usage = {UsageMeasure.PEOPLE: 65, UsageMeasure.STORED_BYTES: 1_000}
    addition = {UsageMeasure.PEOPLE: 2, UsageMeasure.RELATIONSHIPS: 3, UsageMeasure.STORED_BYTES: 500}
    assert usage_with(usage, addition) == {UsageMeasure.PEOPLE: 67, UsageMeasure.STORED_BYTES: 1_500}


@dataclass(frozen=True, slots=True, kw_only=True)
class AllowanceReading:
    allowance: FamilyTreeAllowance
    reading_limits: ReadingLimits


READING_BY_ALLOWANCE: dict[str, AllowanceReading] = {
    "guest": AllowanceReading(
        allowance=GUEST_ALLOWANCE,
        reading_limits=ReadingLimits(
            largest_upload_bytes=2 * MEGABYTE,
            most_upload_lines=50_000,
            people_ceiling=300,
            most_note_characters=2 * MEGABYTE,
        ),
    ),
    "member": AllowanceReading(
        allowance=MEMBER_ALLOWANCE,
        reading_limits=ReadingLimits(
            largest_upload_bytes=20 * MEGABYTE,
            most_upload_lines=200_000,
            people_ceiling=2_000,
            most_note_characters=20 * MEGABYTE,
        ),
    ),
    "administrator": AllowanceReading(
        allowance=ADMINISTRATOR_ALLOWANCE,
        reading_limits=ReadingLimits(
            largest_upload_bytes=20 * MEGABYTE,
            most_upload_lines=500_000,
            people_ceiling=50_000,
            most_note_characters=20 * MEGABYTE,
        ),
    ),
}


@pytest.mark.parametrize("allowance_name", READING_BY_ALLOWANCE)
def test_each_allowance_bounds_the_files_it_reads(allowance_name: str) -> None:
    reading = READING_BY_ALLOWANCE[allowance_name]
    assert reading.allowance.reading_limits() == reading.reading_limits


def two_partners_with_a_child() -> InterchangeDocument:
    profile = PersonProfile(
        given_names="Ada", surname="Byron", sex=Sex.UNKNOWN, birth=LifeEvent(), death=None, biography=""
    )
    people = tuple(InterchangePerson(key=key, profile=profile) for key in ("@I1@", "@I2@"))
    child = InterchangePerson(key="@I3@", profile=profile, photo=PHOTO)
    terms = PartnershipTerms(kind=PartnershipKind.MARRIAGE, start=LifeEvent())
    return InterchangeDocument(
        people=(*people, child),
        parent_links=tuple(
            InterchangeParentLink(parent_key=parent.key, child_key=child.key, kind=ParentLinkKind.BIRTH)
            for parent in people
        ),
        partnerships=(
            InterchangePartnership(first_partner_key="@I1@", second_partner_key="@I2@", terms=terms),
        ),
        skipped=NOTHING_SKIPPED,
    )
