from dataclasses import replace

from family_tree.domain.enums import ParentLinkKind
from family_tree.domain.family_trees import Principal
from family_tree.domain.identifiers import ParentLinkId, PartnershipId, PersonId, TreeId
from family_tree.domain.kinship_rules import (
    ParentLinkProposal,
    ensure_parent_link_allowed,
    ensure_partnership_allowed,
    ensure_profile_plausible,
)
from family_tree.domain.people import Person, PersonProfile
from family_tree.domain.ports import (
    KinshipGraph,
    ParentLinkRepository,
    PartnershipRepository,
    PersonRepository,
    UnitOfWork,
)
from family_tree.domain.read_models import PersonSummary
from family_tree.domain.relationships import (
    NewPersonLinkDraft,
    NewPersonPartnershipDraft,
    ParentLink,
    ParentLinkDraft,
    Partnership,
    PartnershipDraft,
    PartnershipTerms,
)
from family_tree.domain.services.family_trees import FamilyTreeService


class KinshipService:
    def __init__(
        self,
        *,
        unit_of_work: UnitOfWork,
        family_tree_service: FamilyTreeService,
        people: PersonRepository,
        parent_links: ParentLinkRepository,
        partnerships: PartnershipRepository,
        graph: KinshipGraph,
    ) -> None:
        self._unit_of_work = unit_of_work
        self._family_tree_service = family_tree_service
        self._people = people
        self._parent_links = parent_links
        self._partnerships = partnerships
        self._graph = graph

    def link_parent(self, principal: Principal, tree_id: TreeId, draft: ParentLinkDraft) -> ParentLink:
        tree = self._family_tree_service.tree_of(principal, tree_id)
        with self._unit_of_work:
            self._family_tree_service.lock(tree)
            ensure_parent_link_allowed(self._new_link_proposal(tree.id, draft))
            link = self._parent_links.add(tree.id, draft.parent_id, draft.child_id, draft.kind)
            self._family_tree_service.ensure_within_allowance(tree)
            self._unit_of_work.commit()
        return link

    def change_parent_link_kind(
        self, principal: Principal, tree_id: TreeId, link_id: ParentLinkId, kind: ParentLinkKind
    ) -> ParentLink:
        tree = self._family_tree_service.tree_of(principal, tree_id)
        with self._unit_of_work:
            self._family_tree_service.lock(tree)
            changed = replace(self._parent_links.get(tree.id, link_id), kind=kind)
            ensure_parent_link_allowed(self._kind_change_proposal(tree.id, changed))
            self._parent_links.change_kind(changed)
            self._family_tree_service.ensure_within_allowance(tree)
            self._unit_of_work.commit()
        return changed

    def unlink_parent(self, principal: Principal, tree_id: TreeId, link_id: ParentLinkId) -> None:
        tree = self._family_tree_service.tree_of(principal, tree_id)
        with self._unit_of_work:
            self._family_tree_service.lock(tree)
            self._parent_links.get(tree.id, link_id)
            self._parent_links.delete(tree.id, link_id)
            self._unit_of_work.commit()

    def add_partnership(self, principal: Principal, tree_id: TreeId, draft: PartnershipDraft) -> Partnership:
        tree = self._family_tree_service.tree_of(principal, tree_id)
        partner_ids = (draft.first_partner_id, draft.second_partner_id)
        with self._unit_of_work:
            self._family_tree_service.lock(tree)
            ensure_partnership_allowed(partner_ids, draft.terms)
            self._people.get(tree.id, draft.first_partner_id)
            self._people.get(tree.id, draft.second_partner_id)
            partnership = self._partnerships.add(tree.id, partner_ids, draft.terms)
            self._family_tree_service.ensure_within_allowance(tree)
            self._unit_of_work.commit()
        return partnership

    def change_partnership_terms(
        self, principal: Principal, tree_id: TreeId, partnership_id: PartnershipId, terms: PartnershipTerms
    ) -> Partnership:
        tree = self._family_tree_service.tree_of(principal, tree_id)
        with self._unit_of_work:
            self._family_tree_service.lock(tree)
            changed = replace(self._partnerships.get(tree.id, partnership_id), terms=terms)
            ensure_partnership_allowed((changed.first_partner_id, changed.second_partner_id), terms)
            self._partnerships.update_terms(changed)
            self._family_tree_service.ensure_within_allowance(tree)
            self._unit_of_work.commit()
        return changed

    def remove_partnership(
        self, principal: Principal, tree_id: TreeId, partnership_id: PartnershipId
    ) -> None:
        tree = self._family_tree_service.tree_of(principal, tree_id)
        with self._unit_of_work:
            self._family_tree_service.lock(tree)
            self._partnerships.get(tree.id, partnership_id)
            self._partnerships.delete(tree.id, partnership_id)
            self._unit_of_work.commit()

    def add_new_parent(
        self, principal: Principal, tree_id: TreeId, child_id: PersonId, draft: NewPersonLinkDraft
    ) -> Person:
        tree = self._family_tree_service.tree_of(principal, tree_id)
        with self._unit_of_work:
            self._family_tree_service.lock(tree)
            parent = self._add_relative_of(tree.id, child_id, draft.profile)
            link = ParentLinkDraft(parent_id=parent.id, child_id=child_id, kind=draft.kind)
            self._add_allowed_parent_link(tree.id, link)
            self._family_tree_service.ensure_within_allowance(tree)
            self._unit_of_work.commit()
        return parent

    def add_new_child(
        self, principal: Principal, tree_id: TreeId, parent_id: PersonId, draft: NewPersonLinkDraft
    ) -> Person:
        tree = self._family_tree_service.tree_of(principal, tree_id)
        with self._unit_of_work:
            self._family_tree_service.lock(tree)
            child = self._add_relative_of(tree.id, parent_id, draft.profile)
            link = ParentLinkDraft(parent_id=parent_id, child_id=child.id, kind=draft.kind)
            self._add_allowed_parent_link(tree.id, link)
            self._family_tree_service.ensure_within_allowance(tree)
            self._unit_of_work.commit()
        return child

    def add_new_partner(
        self, principal: Principal, tree_id: TreeId, person_id: PersonId, draft: NewPersonPartnershipDraft
    ) -> Person:
        tree = self._family_tree_service.tree_of(principal, tree_id)
        with self._unit_of_work:
            self._family_tree_service.lock(tree)
            partner = self._add_relative_of(tree.id, person_id, draft.profile)
            partner_ids = (person_id, partner.id)
            ensure_partnership_allowed(partner_ids, draft.terms)
            self._partnerships.add(tree.id, partner_ids, draft.terms)
            self._family_tree_service.ensure_within_allowance(tree)
            self._unit_of_work.commit()
        return partner

    def parent_candidates(
        self, principal: Principal, tree_id: TreeId, child_id: PersonId, text: str
    ) -> list[PersonSummary]:
        tree = self._family_tree_service.tree_of(principal, tree_id)
        self._people.get(tree.id, child_id)
        return self._graph.parent_candidates(tree.id, child_id, text)

    def child_candidates(
        self, principal: Principal, tree_id: TreeId, parent_id: PersonId, text: str
    ) -> list[PersonSummary]:
        tree = self._family_tree_service.tree_of(principal, tree_id)
        self._people.get(tree.id, parent_id)
        return self._graph.child_candidates(tree.id, parent_id, text)

    def partner_candidates(
        self, principal: Principal, tree_id: TreeId, person_id: PersonId, text: str
    ) -> list[PersonSummary]:
        tree = self._family_tree_service.tree_of(principal, tree_id)
        self._people.get(tree.id, person_id)
        return self._graph.partner_candidates(tree.id, person_id, text)

    def _add_relative_of(self, tree_id: TreeId, person_id: PersonId, profile: PersonProfile) -> Person:
        self._people.get(tree_id, person_id)
        ensure_profile_plausible(profile)
        return self._people.add(tree_id, profile)

    def _add_allowed_parent_link(self, tree_id: TreeId, draft: ParentLinkDraft) -> None:
        ensure_parent_link_allowed(self._new_link_proposal(tree_id, draft))
        self._parent_links.add(tree_id, draft.parent_id, draft.child_id, draft.kind)

    def _new_link_proposal(self, tree_id: TreeId, draft: ParentLinkDraft) -> ParentLinkProposal:
        parent = self._people.get(tree_id, draft.parent_id)
        child = self._people.get(tree_id, draft.child_id)
        return ParentLinkProposal(
            parent_key=parent.id,
            child_key=child.id,
            kind=draft.kind,
            parent_birth=parent.profile.birth_date(),
            child_birth=child.profile.birth_date(),
            other_parents=tuple(
                (link.parent_id, link.kind) for link in self._parent_links.parents_of(tree_id, child.id)
            ),
            child_is_ancestor_of_parent=self._graph.is_ancestor(tree_id, child.id, parent.id),
        )

    def _kind_change_proposal(self, tree_id: TreeId, changed: ParentLink) -> ParentLinkProposal:
        siblings_links = self._parent_links.parents_of(tree_id, changed.child_id)
        return ParentLinkProposal(
            parent_key=changed.parent_id,
            child_key=changed.child_id,
            kind=changed.kind,
            parent_birth=None,
            child_birth=None,
            other_parents=tuple(
                (link.parent_id, link.kind) for link in siblings_links if link.id != changed.id
            ),
            child_is_ancestor_of_parent=False,
        )
