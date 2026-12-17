from dataclasses import replace

from family_tree.adapters.gedcom.biography import NoteBudget, map_biography, note_budget_of
from family_tree.adapters.gedcom.events import before_first_usable_date, map_life_event
from family_tree.adapters.gedcom.mapped import Collected, Mapped, repeated_identifier
from family_tree.adapters.gedcom.names import map_name
from family_tree.adapters.gedcom.nodes import GedcomFile, GedcomNode
from family_tree.adapters.gedcom.photo_sources import PhotoSource
from family_tree.domain.enums import Sex
from family_tree.domain.interchange import (
    NOTHING_SKIPPED,
    InterchangePerson,
    skipped_records_of,
)
from family_tree.domain.people import LifeEvent, PersonProfile

_SEX_BY_CODE = {"M": Sex.MALE, "F": Sex.FEMALE, "X": Sex.OTHER}


def map_people(
    gedcom: GedcomFile, photos: PhotoSource, most_note_characters: int
) -> Collected[InterchangePerson]:
    people: list[InterchangePerson] = []
    skipped = NOTHING_SKIPPED
    budget = note_budget_of(most_note_characters)
    for individual in gedcom.distinct_records("INDI"):
        person = map_individual(individual, gedcom, photos, budget)
        people.append(person.value)
        skipped = skipped.followed_by(person.skipped)
        budget = budget.after(person.value.profile.biography)
    repeated = skipped_records_of(repeated_identifier(record) for record in gedcom.repeated_records("INDI"))
    return Collected(tuple(people), skipped.followed_by(repeated))


def map_individual(
    individual: GedcomNode, gedcom: GedcomFile, photos: PhotoSource, budget: NoteBudget
) -> Mapped[InterchangePerson]:
    key = individual.reference()
    name = map_name(individual, key)
    birth = _map_birth(individual, key)
    death = _map_death(individual, key)
    biography = map_biography(individual, key, gedcom, budget)
    photo = photos.photo_of(individual)
    profile = PersonProfile(
        given_names=name.value.given_names,
        surname=name.value.surname,
        sex=_SEX_BY_CODE.get(individual.child_text("SEX").strip().upper(), Sex.UNKNOWN),
        birth=birth.value,
        death=death.value,
        biography=biography.value,
    )
    skipped = name.skipped.followed_by(birth.skipped, death.skipped, biography.skipped, photo.skipped)
    return Mapped(InterchangePerson(key=key, profile=profile, photo=photo.value), skipped)


def _map_birth(individual: GedcomNode, key: str) -> Mapped[LifeEvent]:
    birth = map_life_event(individual.first_child("BIRT"), f"{key} BIRT")
    if birth.value.date is not None:
        return birth
    baptism_bound = before_first_usable_date(individual.children_tagged("CHR", "BAPM"))
    return Mapped(replace(birth.value, date=baptism_bound), birth.skipped)


def _map_death(individual: GedcomNode, key: str) -> Mapped[LifeEvent | None]:
    death_event = individual.first_child("DEAT")
    burials = individual.children_tagged("BURI", "CREM")
    if death_event is None and not burials:
        return Mapped(None)
    death = map_life_event(death_event, f"{key} DEAT")
    if death.value.date is not None:
        return Mapped(death.value, death.skipped)
    return Mapped(replace(death.value, date=before_first_usable_date(burials)), death.skipped)
