from typing import Any

import pytest

from family_tree.domain.dates import CalendarDate, GenealogicalDate
from family_tree.domain.enums import DateQualifier, ParentLinkKind, PartnershipEndReason, PartnershipKind, Sex
from family_tree.domain.errors import InvalidInput
from family_tree.domain.import_vetting import vet_document
from family_tree.domain.interchange import (
    MAX_LISTED_SKIPS,
    NOTHING_SKIPPED,
    InterchangeDocument,
    InterchangeParentLink,
    InterchangePartnership,
    InterchangePerson,
    SkippedRecord,
    SkippedRecords,
)
from family_tree.domain.people import LifeEvent, PersonProfile
from family_tree.domain.relationships import PartnershipEnd, PartnershipTerms
from tests.contract import ContractCase, assert_matches, case_ids


def on(year: int) -> GenealogicalDate:
    return GenealogicalDate(DateQualifier.EXACT, CalendarDate(year))


def person(key: str, born: int | None, died: int | None = None) -> InterchangePerson:
    death = None if died is None else LifeEvent(date=on(died))
    profile = PersonProfile(
        given_names=key,
        surname="Test",
        sex=Sex.UNKNOWN,
        birth=LifeEvent(date=None if born is None else on(born)),
        death=death,
        biography="",
    )
    return InterchangePerson(key=key, profile=profile)


def link(parent: str, child: str, kind: ParentLinkKind = ParentLinkKind.BIRTH) -> InterchangeParentLink:
    return InterchangeParentLink(parent_key=parent, child_key=child, kind=kind)


def partnership(
    first: str, second: str, start: int | None = None, end: int | None = None
) -> InterchangePartnership:
    ending = None if end is None else PartnershipEnd(reason=PartnershipEndReason.DIVORCE, date=on(end))
    terms = PartnershipTerms(
        kind=PartnershipKind.MARRIAGE, start=LifeEvent(date=None if start is None else on(start)), end=ending
    )
    return InterchangePartnership(first_partner_key=first, second_partner_key=second, terms=terms)


def _base_input() -> dict[str, Any]:
    return {
        "people": (person("grandfather", 1730), person("father", 1766), person("child", 1809)),
        "parent_links": (link("grandfather", "father"), link("father", "child")),
        "partnerships": (),
        "skipped": NOTHING_SKIPPED,
    }


def _base_expected() -> dict[str, Any]:
    return {"parent_links": 2, "partnerships": 0, "skipped_reasons": [], "death_dates": 0}


CASES: list[ContractCase] = [
    {"id": "clean document", "input_overrides": {}, "expected_overrides": {}},
    {
        "id": "link to a missing person",
        "input_overrides": {"parent_links": (link("grandfather", "father"), link("stranger", "child"))},
        "expected_overrides": {
            "parent_links": 1,
            "skipped_reasons": ["It refers to a person who is not in the file."],
        },
    },
    {
        "id": "loop through three generations",
        "input_overrides": {
            "parent_links": (
                link("grandfather", "father"),
                link("father", "child"),
                link("child", "grandfather"),
            )
        },
        "expected_overrides": {"skipped_reasons": ["The child is already an ancestor of this parent."]},
    },
    {
        "id": "parent born after the child",
        "input_overrides": {"parent_links": (link("grandfather", "father"), link("child", "father"))},
        "expected_overrides": {
            "parent_links": 1,
            "skipped_reasons": ["The parent was born after the child."],
        },
    },
    {
        "id": "duplicate link",
        "input_overrides": {
            "parent_links": (link("grandfather", "father"), link("father", "child"), link("father", "child"))
        },
        "expected_overrides": {"skipped_reasons": ["This person is already a parent of the child."]},
    },
    {
        "id": "death before birth keeps the person without the date",
        "input_overrides": {
            "people": (person("grandfather", 1730, died=1700), person("father", 1766), person("child", 1809))
        },
        "expected_overrides": {
            "skipped_reasons": ["The death date is before the birth date. The death date is left out."],
        },
    },
    {
        "id": "partnership that ends before it starts",
        "input_overrides": {"partnerships": (partnership("grandfather", "father", start=1800, end=1790),)},
        "expected_overrides": {"skipped_reasons": ["The marriage ends before it starts."]},
    },
    {
        "id": "partnership with a missing partner",
        "input_overrides": {"partnerships": (partnership("grandfather", "nobody"),)},
        "expected_overrides": {"skipped_reasons": ["It refers to a person who is not in the file."]},
    },
    {
        "id": "valid partnership",
        "input_overrides": {"partnerships": (partnership("grandfather", "father", start=1790, end=1800),)},
        "expected_overrides": {"partnerships": 1},
    },
    {
        "id": "earlier skips are kept",
        "input_overrides": {
            "skipped": SkippedRecords(listed=(SkippedRecord(location="INDI.OCCU", reason="2 occupations"),))
        },
        "expected_overrides": {"skipped_reasons": ["2 occupations"]},
    },
]


@pytest.mark.parametrize("case", CASES, ids=case_ids(CASES))
def test_vetting(case: ContractCase) -> None:
    vetted = vet_document(InterchangeDocument(**(_base_input() | case["input_overrides"])))
    actual = {
        "parent_links": len(vetted.parent_links),
        "partnerships": len(vetted.partnerships),
        "skipped_reasons": [record.reason for record in vetted.skipped.listed],
        "death_dates": sum(entry.profile.death_date() is not None for entry in vetted.people),
    }
    assert_matches(actual, _base_expected() | case["expected_overrides"])


CHAIN = 300


def chain_people() -> tuple[InterchangePerson, ...]:
    return tuple(person(f"P{index}", None) for index in range(CHAIN))


def chain_links() -> list[InterchangeParentLink]:
    return [link(f"P{index}", f"P{index + 1}") for index in range(CHAIN - 1)]


@pytest.mark.parametrize(
    "links",
    [
        [*chain_links(), link(f"P{CHAIN - 1}", "P0")],
        [*reversed(chain_links()), link(f"P{CHAIN - 1}", "P0")],
        [link(f"P{CHAIN - 1}", "P0"), *chain_links()],
    ],
    ids=["oldest first", "youngest first", "the loop first"],
)
def test_the_link_that_closes_a_loop_is_skipped_in_any_order(links: list[InterchangeParentLink]) -> None:
    vetted = vet_document(document_of(chain_people(), links))
    closing = f"{links[-1].parent_key} parent of {links[-1].child_key}"
    assert len(vetted.parent_links) == CHAIN - 1
    assert [record.location for record in vetted.skipped.listed] == [closing]


@pytest.mark.parametrize(
    "links", [chain_links(), list(reversed(chain_links()))], ids=["oldest first", "youngest first"]
)
def test_a_long_line_of_ancestors_costs_a_few_steps_a_link_in_either_order(
    monkeypatch: pytest.MonkeyPatch, links: list[InterchangeParentLink]
) -> None:
    monkeypatch.setattr("family_tree.domain.import_vetting.SEARCH_STEPS_AT_LEAST", 0)
    monkeypatch.setattr("family_tree.domain.import_vetting.SEARCH_STEPS_PER_LINK", 3)
    assert len(vet_document(document_of(chain_people(), links)).parent_links) == CHAIN - 1


def test_an_import_whose_links_cannot_be_checked_cheaply_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("family_tree.domain.import_vetting.SEARCH_STEPS_AT_LEAST", 0)
    monkeypatch.setattr("family_tree.domain.import_vetting.SEARCH_STEPS_PER_LINK", 1)
    with pytest.raises(InvalidInput) as raised:
        vet_document(crossed_chains())
    expected = ("gedcom.too_complex", "The family links in this file are too tangled to check.")
    assert (raised.value.code, raised.value.message) == expected


def test_crossed_chains_are_checked_within_the_real_budget() -> None:
    document = crossed_chains()
    assert len(vet_document(document).parent_links) == len(document.parent_links)


def test_skipped_links_past_the_listed_number_are_counted() -> None:
    links = [link("stranger", f"P{index}") for index in range(MAX_LISTED_SKIPS + 50)]
    vetted = vet_document(document_of(chain_people(), links))
    assert (len(vetted.skipped.listed), vetted.skipped.unlisted_count) == (MAX_LISTED_SKIPS, 50)


def crossed_chains() -> InterchangeDocument:
    people = tuple(person(f"{side}{index}", None) for side in "AB" for index in range(50))
    chains = [link(f"{side}{index}", f"{side}{index + 1}") for side in "AB" for index in range(49)]
    crossing = [
        link(f"A{parent}", f"B{child}", ParentLinkKind.OTHER)
        for parent in range(25, 50)
        for child in range(1, 25)
    ]
    return document_of(people, [*chains, *crossing])


def document_of(
    people: tuple[InterchangePerson, ...], links: list[InterchangeParentLink]
) -> InterchangeDocument:
    return InterchangeDocument(
        people=people, parent_links=tuple(links), partnerships=(), skipped=NOTHING_SKIPPED
    )
