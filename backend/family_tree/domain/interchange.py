from collections.abc import Iterable
from dataclasses import dataclass
from itertools import islice

from family_tree.domain.enums import ParentLinkKind
from family_tree.domain.identifiers import PersonId
from family_tree.domain.people import PersonProfile
from family_tree.domain.photos import Photo
from family_tree.domain.relationships import ParentLink, Partnership, PartnershipTerms

MAX_LISTED_SKIPS = 200


@dataclass(frozen=True, slots=True, kw_only=True)
class InterchangePerson:
    key: str
    profile: PersonProfile
    photo: Photo | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class InterchangeParentLink:
    parent_key: str
    child_key: str
    kind: ParentLinkKind


@dataclass(frozen=True, slots=True, kw_only=True)
class InterchangePartnership:
    first_partner_key: str
    second_partner_key: str
    terms: PartnershipTerms


@dataclass(frozen=True, slots=True, kw_only=True)
class SkippedRecord:
    location: str
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class SkippedRecords:
    listed: tuple[SkippedRecord, ...] = ()
    unlisted_count: int = 0

    def count(self) -> int:
        return len(self.listed) + self.unlisted_count

    def followed_by(self, *later: "SkippedRecords") -> "SkippedRecords":
        joined = self
        for skipped in later:
            joined = joined._followed_by_one(skipped)
        return joined

    def _followed_by_one(self, later: "SkippedRecords") -> "SkippedRecords":
        if not later.listed and not later.unlisted_count:
            return self
        room = max(MAX_LISTED_SKIPS - len(self.listed), 0)
        moved_count = max(len(later.listed) - room, 0)
        return SkippedRecords(
            listed=self.listed + later.listed[:room],
            unlisted_count=self.unlisted_count + moved_count + later.unlisted_count,
        )


NOTHING_SKIPPED = SkippedRecords()


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadingLimits:
    largest_upload_bytes: int
    most_upload_lines: int
    people_ceiling: int
    most_note_characters: int


@dataclass(frozen=True, slots=True, kw_only=True)
class InterchangeDocument:
    people: tuple[InterchangePerson, ...]
    parent_links: tuple[InterchangeParentLink, ...]
    partnerships: tuple[InterchangePartnership, ...]
    skipped: SkippedRecords


@dataclass(frozen=True, slots=True, kw_only=True)
class TreeRelationships:
    parent_links: tuple[ParentLink, ...]
    partnerships: tuple[Partnership, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class PersonPhoto:
    person_id: PersonId
    photo: Photo


@dataclass(frozen=True, slots=True, kw_only=True)
class ImportReport:
    people_count: int
    parent_link_count: int
    partnership_count: int
    photo_count: int
    skipped: tuple[SkippedRecord, ...]
    skipped_count: int


@dataclass(frozen=True, slots=True, kw_only=True)
class ImportOutcome:
    report: ImportReport
    home_person_id: PersonId | None


def skipped_records_of(records: Iterable[SkippedRecord]) -> SkippedRecords:
    remaining = iter(records)
    listed = tuple(islice(remaining, MAX_LISTED_SKIPS))
    return SkippedRecords(listed=listed, unlisted_count=sum(1 for _ in remaining))
