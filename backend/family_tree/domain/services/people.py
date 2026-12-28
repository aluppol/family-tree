from collections.abc import Mapping, Sequence

from family_tree.domain.family_trees import Principal
from family_tree.domain.identifiers import PersonId, TreeId
from family_tree.domain.kinship_rules import FamilyBirths, ensure_birth_fits_family, ensure_profile_plausible
from family_tree.domain.people import Person, PersonChange, PersonProfile
from family_tree.domain.ports import (
    ParentLinkRepository,
    PartnershipRepository,
    PersonRepository,
    PhotoStore,
    UnitOfWork,
)
from family_tree.domain.read_models import (
    ParentRelation,
    PartnerRelation,
    PeoplePage,
    PeopleQuery,
    PersonDossier,
    PersonSummary,
)
from family_tree.domain.relationships import ParentLink, Partnership
from family_tree.domain.services.family_trees import FamilyTreeService


class PeopleService:
    def __init__(
        self,
        *,
        unit_of_work: UnitOfWork,
        family_tree_service: FamilyTreeService,
        people: PersonRepository,
        parent_links: ParentLinkRepository,
        partnerships: PartnershipRepository,
        photos: PhotoStore,
    ) -> None:
        self._unit_of_work = unit_of_work
        self._family_tree_service = family_tree_service
        self._people = people
        self._parent_links = parent_links
        self._partnerships = partnerships
        self._photos = photos

    def search(self, principal: Principal, tree_id: TreeId, query: PeopleQuery) -> PeoplePage:
        return self._people.search(self._family_tree_service.tree_of(principal, tree_id).id, query)

    def dossier(self, principal: Principal, tree_id: TreeId, person_id: PersonId) -> PersonDossier:
        tree = self._family_tree_service.tree_of(principal, tree_id)
        person = self._people.get(tree.id, person_id)
        parents = self._parent_links.parents_of(tree.id, person_id)
        children = self._parent_links.children_of(tree.id, person_id)
        partnerships = self._partnerships.of_person(tree.id, person_id)
        relative_ids = _relative_ids(person_id, [*parents, *children], partnerships)
        relatives = {summary.id: summary for summary in self._people.summaries(tree.id, relative_ids)}
        return PersonDossier(
            person=person,
            has_photo=self._photos.has_photo(tree.id, person_id),
            parents=tuple(ParentRelation(link=link, relative=relatives[link.parent_id]) for link in parents),
            children=tuple(ParentRelation(link=link, relative=relatives[link.child_id]) for link in children),
            partnerships=_partner_relations(person_id, partnerships, relatives),
        )

    def create(self, principal: Principal, tree_id: TreeId, profile: PersonProfile) -> Person:
        ensure_profile_plausible(profile)
        tree = self._family_tree_service.tree_of(principal, tree_id)
        with self._unit_of_work:
            self._family_tree_service.lock(tree)
            person = self._people.add(tree.id, profile)
            self._family_tree_service.ensure_within_allowance(tree)
            self._unit_of_work.commit()
        return person

    def update(
        self, principal: Principal, tree_id: TreeId, person_id: PersonId, change: PersonChange
    ) -> None:
        ensure_profile_plausible(change.profile)
        tree = self._family_tree_service.tree_of(principal, tree_id)
        with self._unit_of_work:
            self._family_tree_service.lock(tree)
            self._people.get(tree.id, person_id)
            ensure_birth_fits_family(change.profile.birth_date(), self._family_births(tree.id, person_id))
            self._people.update_unless_changed_meanwhile(
                Person(
                    id=person_id, tree_id=tree.id, profile=change.profile, updated_at=change.edited_version
                )
            )
            self._family_tree_service.ensure_within_allowance(tree)
            self._unit_of_work.commit()

    def delete(self, principal: Principal, tree_id: TreeId, person_id: PersonId) -> None:
        tree = self._family_tree_service.tree_of(principal, tree_id)
        with self._unit_of_work:
            self._family_tree_service.lock(tree)
            self._people.get(tree.id, person_id)
            self._people.delete(tree.id, person_id)
            self._unit_of_work.commit()

    def _family_births(self, tree_id: TreeId, person_id: PersonId) -> FamilyBirths:
        parent_ids = [link.parent_id for link in self._parent_links.parents_of(tree_id, person_id)]
        child_ids = [link.child_id for link in self._parent_links.children_of(tree_id, person_id)]
        births = {
            summary.id: summary.birth_date
            for summary in self._people.summaries(tree_id, parent_ids + child_ids)
        }
        return FamilyBirths(
            parents=tuple(birth for parent_id in parent_ids if (birth := births[parent_id]) is not None),
            children=tuple(birth for child_id in child_ids if (birth := births[child_id]) is not None),
        )


def _relative_ids(
    person_id: PersonId, links: Sequence[ParentLink], partnerships: Sequence[Partnership]
) -> list[PersonId]:
    linked = {link.parent_id for link in links} | {link.child_id for link in links}
    partners = {partnership.partner_of(person_id) for partnership in partnerships}
    return sorted((linked | partners) - {person_id})


def _partner_relations(
    person_id: PersonId, partnerships: Sequence[Partnership], relatives: Mapping[PersonId, PersonSummary]
) -> tuple[PartnerRelation, ...]:
    return tuple(
        PartnerRelation(partnership=partnership, partner=relatives[partnership.partner_of(person_id)])
        for partnership in partnerships
    )
