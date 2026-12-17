from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

from family_tree.domain.dates import GenealogicalDate
from family_tree.domain.enums import ParentLinkKind
from family_tree.domain.errors import InvalidInput, RuleViolation
from family_tree.domain.interchange import (
    NOTHING_SKIPPED,
    InterchangeDocument,
    InterchangeParentLink,
    InterchangePartnership,
    InterchangePerson,
    SkippedRecord,
    SkippedRecords,
    skipped_records_of,
)
from family_tree.domain.kinship_rules import (
    ParentLinkProposal,
    find_parent_link_violation,
    find_partnership_violation,
    find_profile_violation,
)
from family_tree.domain.people import LifeEvent

type OtherParents = tuple[tuple[str, ParentLinkKind], ...]

UNKNOWN_PERSON = RuleViolation("kinship.unknown_person", "It refers to a person who is not in the file.")
SEARCH_STEPS_PER_LINK = 10
SEARCH_STEPS_AT_LEAST = 100_000
TOO_COMPLEX = "The family links in this file are too tangled to check."


@dataclass(frozen=True, slots=True, kw_only=True)
class _Vetted[T]:
    accepted: tuple[T, ...]
    skipped: SkippedRecords


@dataclass(frozen=True, slots=True, kw_only=True)
class _AncestrySearch:
    is_ancestor: bool
    steps_taken: int


def vet_document(document: InterchangeDocument) -> InterchangeDocument:
    people = _vet_people(document.people)
    births = {person.key: person.profile.birth_date() for person in people.accepted}
    parent_links = _vet_parent_links(document.parent_links, births)
    partnerships = _vet_partnerships(document.partnerships, births.keys())
    return InterchangeDocument(
        people=people.accepted,
        parent_links=parent_links.accepted,
        partnerships=partnerships.accepted,
        skipped=document.skipped.followed_by(people.skipped, parent_links.skipped, partnerships.skipped),
    )


def _vet_people(people: Sequence[InterchangePerson]) -> _Vetted[InterchangePerson]:
    accepted: list[InterchangePerson] = []
    skipped = NOTHING_SKIPPED
    for person in people:
        violation = find_profile_violation(person.profile)
        death = person.profile.death
        if violation is None or death is None:
            accepted.append(person)
        else:
            accepted.append(_without_death_date(person, death))
            skipped = skipped.followed_by(_skipped_death_date(person, violation))
    return _Vetted(accepted=tuple(accepted), skipped=skipped)


def _without_death_date(person: InterchangePerson, death: LifeEvent) -> InterchangePerson:
    return replace(person, profile=replace(person.profile, death=replace(death, date=None)))


def _skipped_death_date(person: InterchangePerson, violation: RuleViolation) -> SkippedRecords:
    reason = f"{violation.message} The death date is left out."
    return SkippedRecords(listed=(SkippedRecord(location=f"{person.key} DEAT DATE", reason=reason),))


def _vet_parent_links(
    links: Sequence[InterchangeParentLink], births: Mapping[str, GenealogicalDate | None]
) -> _Vetted[InterchangeParentLink]:
    accepted = _AcceptedLinks()
    skipped = NOTHING_SKIPPED
    steps_left = SEARCH_STEPS_PER_LINK * len(links) + SEARCH_STEPS_AT_LEAST
    for link in links:
        if not _has_both_persons_in_the_file(link, births):
            skipped = skipped.followed_by(_skipped_parent_link(link, UNKNOWN_PERSON))
            continue
        search = accepted.ancestry_search(
            ancestor_key=link.child_key, descendant_key=link.parent_key, steps_left=steps_left
        )
        steps_left -= search.steps_taken
        if steps_left < 0:
            raise InvalidInput("gedcom.too_complex", TOO_COMPLEX)
        violation = _parent_link_violation(
            link, births, accepted.parents_of(link.child_key), is_child_ancestor_of_parent=search.is_ancestor
        )
        if violation is None:
            accepted.add(link)
        else:
            skipped = skipped.followed_by(_skipped_parent_link(link, violation))
    return _Vetted(accepted=accepted.links(), skipped=skipped)


def _has_both_persons_in_the_file(
    link: InterchangeParentLink, births: Mapping[str, GenealogicalDate | None]
) -> bool:
    return link.parent_key in births and link.child_key in births


def _parent_link_violation(
    link: InterchangeParentLink,
    births: Mapping[str, GenealogicalDate | None],
    other_parents: OtherParents,
    *,
    is_child_ancestor_of_parent: bool,
) -> RuleViolation | None:
    proposal = ParentLinkProposal(
        parent_key=link.parent_key,
        child_key=link.child_key,
        kind=link.kind,
        parent_birth=births[link.parent_key],
        child_birth=births[link.child_key],
        other_parents=other_parents,
        child_is_ancestor_of_parent=is_child_ancestor_of_parent,
    )
    return find_parent_link_violation(proposal)


def _skipped_parent_link(link: InterchangeParentLink, violation: RuleViolation) -> SkippedRecords:
    location = f"{link.parent_key} parent of {link.child_key}"
    return SkippedRecords(listed=(SkippedRecord(location=location, reason=violation.message),))


class _AcceptedLinks:
    def __init__(self) -> None:
        self._accepted: list[InterchangeParentLink] = []
        self._parents: dict[str, OtherParents] = {}
        self._parent_keys: dict[str, list[str]] = {}
        self._children: dict[str, list[str]] = {}

    def links(self) -> tuple[InterchangeParentLink, ...]:
        return tuple(self._accepted)

    def parents_of(self, child_key: str) -> OtherParents:
        return self._parents.get(child_key, ())

    def ancestry_search(self, *, ancestor_key: str, descendant_key: str, steps_left: int) -> _AncestrySearch:
        upward = _Search(descendant_key, self._parent_keys)
        downward = _Search(ancestor_key, self._children)
        while upward.is_open() and downward.is_open():
            for search, other in ((upward, downward), (downward, upward)):
                search.advance()
                steps_taken = upward.examined_count + downward.examined_count
                is_ancestor = search.has_reached(other)
                if is_ancestor or steps_taken > steps_left:
                    return _AncestrySearch(is_ancestor=is_ancestor, steps_taken=steps_taken)
        return _AncestrySearch(is_ancestor=False, steps_taken=upward.examined_count + downward.examined_count)

    def add(self, link: InterchangeParentLink) -> None:
        self._accepted.append(link)
        self._parents[link.child_key] = (*self.parents_of(link.child_key), (link.parent_key, link.kind))
        self._parent_keys.setdefault(link.child_key, []).append(link.parent_key)
        self._children.setdefault(link.parent_key, []).append(link.child_key)


class _Search:
    def __init__(self, start_key: str, neighbours: Mapping[str, Sequence[str]]) -> None:
        self.examined_count = 0
        self._seen = {start_key}
        self._pending = [start_key]
        self._found: list[str] = []
        self._neighbours = neighbours

    def is_open(self) -> bool:
        return bool(self._pending)

    def has_reached(self, other: "_Search") -> bool:
        return other.has_seen_any(self._found)

    def has_seen_any(self, keys: Iterable[str]) -> bool:
        return not self._seen.isdisjoint(keys)

    def advance(self) -> None:
        neighbours = self._neighbours.get(self._pending.pop(), ())
        self._found = [key for key in neighbours if key not in self._seen]
        self._seen.update(self._found)
        self._pending.extend(self._found)
        self.examined_count += len(neighbours)


def _vet_partnerships(
    partnerships: Sequence[InterchangePartnership], known_keys: Iterable[str]
) -> _Vetted[InterchangePartnership]:
    keys = frozenset(known_keys)
    verdicts = [(partnership, _partnership_violation(partnership, keys)) for partnership in partnerships]
    skipped = (
        SkippedRecord(
            location=f"{partnership.first_partner_key} partner of {partnership.second_partner_key}",
            reason=violation.message,
        )
        for partnership, violation in verdicts
        if violation is not None
    )
    return _Vetted(
        accepted=tuple(partnership for partnership, violation in verdicts if violation is None),
        skipped=skipped_records_of(skipped),
    )


def _partnership_violation(partnership: InterchangePartnership, keys: frozenset[str]) -> RuleViolation | None:
    partner_keys = (partnership.first_partner_key, partnership.second_partner_key)
    if not keys.issuperset(partner_keys):
        return UNKNOWN_PERSON
    return find_partnership_violation(partner_keys, partnership.terms)
