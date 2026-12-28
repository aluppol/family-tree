from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType

from family_tree.domain.enums import UsageMeasure
from family_tree.domain.errors import FamilyTreeTooLargeToShare, InvalidInput, RuleViolation
from family_tree.domain.interchange import InterchangeDocument, ReadingLimits

MEGABYTE = 1024 * 1024
QUANTITY_PHRASES: Mapping[UsageMeasure, Callable[[int], str]] = MappingProxyType(
    {
        UsageMeasure.PEOPLE: lambda people: f"{people:,} people",
        UsageMeasure.RELATIONSHIPS: lambda relationships: f"{relationships:,} parent links and marriages",
        UsageMeasure.STORED_BYTES: lambda stored_bytes: (
            f"{stored_bytes / MEGABYTE:g} MB of family data and photos"
        ),
    }
)

type FamilyTreeUsage = Mapping[UsageMeasure, int]


@dataclass(frozen=True, slots=True, kw_only=True)
class FamilyTreeAllowance:
    family_tree_phrase: str
    ceilings: Mapping[UsageMeasure, int]
    largest_upload_bytes: int
    most_upload_lines: int

    def reading_limits(self) -> ReadingLimits:
        return ReadingLimits(
            largest_upload_bytes=self.largest_upload_bytes,
            most_upload_lines=self.most_upload_lines,
            people_ceiling=self.ceilings[UsageMeasure.PEOPLE],
            most_note_characters=self.largest_upload_bytes,
        )


MEMBER_ALLOWANCE = FamilyTreeAllowance(
    family_tree_phrase="A family tree here",
    ceilings=MappingProxyType(
        {
            UsageMeasure.PEOPLE: 2_000,
            UsageMeasure.RELATIONSHIPS: 10_000,
            UsageMeasure.STORED_BYTES: 200 * MEGABYTE,
        }
    ),
    largest_upload_bytes=20 * MEGABYTE,
    most_upload_lines=200_000,
)
ADMINISTRATOR_ALLOWANCE = FamilyTreeAllowance(
    family_tree_phrase="A family tree here",
    ceilings=MappingProxyType({UsageMeasure.PEOPLE: 50_000}),
    largest_upload_bytes=20 * MEGABYTE,
    most_upload_lines=500_000,
)
GUEST_ALLOWANCE = FamilyTreeAllowance(
    family_tree_phrase="The demo sandbox",
    ceilings=MappingProxyType(
        {
            UsageMeasure.PEOPLE: 300,
            UsageMeasure.RELATIONSHIPS: 1_500,
            UsageMeasure.STORED_BYTES: 5 * MEGABYTE // 2,
        }
    ),
    largest_upload_bytes=2 * MEGABYTE,
    most_upload_lines=50_000,
)


def usage_of_document(document: InterchangeDocument) -> FamilyTreeUsage:
    photos = (person.photo for person in document.people if person.photo is not None)
    return {
        UsageMeasure.PEOPLE: len(document.people),
        UsageMeasure.RELATIONSHIPS: len(document.parent_links) + len(document.partnerships),
        UsageMeasure.STORED_BYTES: sum(len(photo.content) for photo in photos),
    }


def usage_with(usage: FamilyTreeUsage, addition: FamilyTreeUsage) -> FamilyTreeUsage:
    return {measure: amount + addition[measure] for measure, amount in usage.items()}


def ensure_usage_allowed(allowance: FamilyTreeAllowance, usage: FamilyTreeUsage) -> None:
    violation = find_usage_violation(allowance, usage)
    if violation is not None:
        raise violation


def find_usage_violation(allowance: FamilyTreeAllowance, usage: FamilyTreeUsage) -> RuleViolation | None:
    measure = _find_measure_over_its_ceiling(allowance, usage)
    return None if measure is None else _limit_reached(allowance, measure)


def find_sharing_refusal(usage: FamilyTreeUsage) -> FamilyTreeTooLargeToShare | None:
    measure = _find_measure_over_its_ceiling(MEMBER_ALLOWANCE, usage)
    return None if measure is None else _too_large_to_share(measure)


def ensure_upload_allowed(allowance: FamilyTreeAllowance, upload_bytes: int) -> None:
    if upload_bytes > allowance.largest_upload_bytes:
        largest = f"{allowance.largest_upload_bytes / MEGABYTE:g} MB"
        raise InvalidInput("gedcom.too_large", f"The file is larger than {largest}.")


def _find_measure_over_its_ceiling(
    allowance: FamilyTreeAllowance, usage: FamilyTreeUsage
) -> UsageMeasure | None:
    exceeded = (measure for measure, ceiling in allowance.ceilings.items() if usage[measure] > ceiling)
    return next(exceeded, None)


def _limit_reached(allowance: FamilyTreeAllowance, measure: UsageMeasure) -> RuleViolation:
    quantity = _ceiling_phrase(allowance, measure)
    return RuleViolation(
        "family_tree.limit_reached", f"{allowance.family_tree_phrase} holds at most {quantity}."
    )


def _too_large_to_share(measure: UsageMeasure) -> FamilyTreeTooLargeToShare:
    quantity = _ceiling_phrase(MEMBER_ALLOWANCE, measure)
    return FamilyTreeTooLargeToShare(
        "family_tree.too_large_to_share",
        f"A shared family tree holds at most {quantity}; this one holds more, so it cannot take new members.",
    )


def _ceiling_phrase(allowance: FamilyTreeAllowance, measure: UsageMeasure) -> str:
    return QUANTITY_PHRASES[measure](allowance.ceilings[measure])
