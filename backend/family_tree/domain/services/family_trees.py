from family_tree.domain.allowances import (
    MEMBER_ALLOWANCE,
    FamilyTreeAllowance,
    FamilyTreeUsage,
    ensure_upload_allowed,
    ensure_usage_allowed,
    find_sharing_refusal,
    usage_of_document,
    usage_with,
)
from family_tree.domain.errors import FamilyTreeTooLargeToShare
from family_tree.domain.family_trees import (
    FamilyTree,
    FamilyTreeName,
    FamilyTreeOverview,
    Principal,
    allowance_of_tree,
    family_tree_not_found,
    sandbox_key_of,
)
from family_tree.domain.identifiers import PersonId, TreeId
from family_tree.domain.interchange import InterchangeDocument, ReadingLimits
from family_tree.domain.ports import (
    FamilyTreeMeter,
    FamilyTreeRepository,
    MemberRepository,
    PersonRepository,
    TreeMembershipRepository,
    UnitOfWork,
)


class FamilyTreeService:
    def __init__(
        self,
        *,
        unit_of_work: UnitOfWork,
        trees: FamilyTreeRepository,
        memberships: TreeMembershipRepository,
        members: MemberRepository,
        people: PersonRepository,
        meter: FamilyTreeMeter,
    ) -> None:
        self._unit_of_work = unit_of_work
        self._trees = trees
        self._memberships = memberships
        self._members = members
        self._people = people
        self._meter = meter

    def tree_of(self, principal: Principal, tree_id: TreeId) -> FamilyTree:
        if principal.is_member():
            tree = self._trees.find_tree_of_member(tree_id, principal.subject)
        else:
            sandbox = self._trees.find_sandbox_of(sandbox_key_of(principal))
            tree = None if sandbox is None or sandbox.tree.id != tree_id else sandbox.tree
        if tree is None:
            raise family_tree_not_found()
        return tree

    def overview(self, principal: Principal, tree_id: TreeId) -> FamilyTreeOverview:
        tree = self.tree_of(principal, tree_id)
        return FamilyTreeOverview(
            tree=tree,
            home_person_id=self.find_home_person_id(principal, tree),
            people_count=self._people.count(tree.id),
            allowance=allowance_of_tree(tree, self._memberships.count_non_administrators(tree.id)),
        )

    def record_opening(self, principal: Principal, tree_id: TreeId) -> None:
        tree = self.tree_of(principal, tree_id)
        if not principal.is_member():
            return
        member = self._members.get_by_subject(principal.subject)
        with self._unit_of_work:
            self._memberships.record_opening(tree.id, member.id)
            self._unit_of_work.commit()

    def rename(self, principal: Principal, tree_id: TreeId, name: FamilyTreeName) -> None:
        tree = self.tree_of(principal, tree_id)
        with self._unit_of_work:
            self.lock(tree)
            self._trees.rename(tree.id, name)
            self._unit_of_work.commit()

    def find_home_person_id(self, principal: Principal, tree: FamilyTree) -> PersonId | None:
        if not principal.is_member():
            sandbox = self._trees.find_sandbox_of(sandbox_key_of(principal))
            return None if sandbox is None else sandbox.home_person_id
        member = self._members.get_by_subject(principal.subject)
        membership = self._memberships.find_membership(tree.id, member.id)
        return None if membership is None else membership.home_person_id

    def choose_home_person(self, principal: Principal, tree_id: TreeId, person_id: PersonId | None) -> None:
        tree = self.tree_of(principal, tree_id)
        with self._unit_of_work:
            self.lock(tree)
            if person_id is not None:
                self._people.get(tree.id, person_id)
            if principal.is_member():
                member = self._members.get_by_subject(principal.subject)
                self._memberships.set_home_person(tree.id, member.id, person_id)
            else:
                self._trees.set_sandbox_home_person(tree.id, person_id)
            self._unit_of_work.commit()

    def set_home_person_if_unset(
        self, principal: Principal, tree: FamilyTree, person_id: PersonId | None
    ) -> None:
        if not principal.is_member():
            self._trees.set_sandbox_home_person_if_unset(tree.id, person_id)
            return
        member = self._members.get_by_subject(principal.subject)
        self._memberships.set_home_person_if_unset(tree.id, member.id, person_id)

    def lock(self, tree: FamilyTree) -> None:
        self._trees.lock(tree.id)

    def ensure_within_allowance(self, tree: FamilyTree) -> None:
        allowance = allowance_of_tree(tree, self._memberships.count_non_administrators(tree.id))
        ensure_usage_allowed(allowance, self._measured_usage(tree, allowance))

    def ensure_document_within_allowance(self, tree: FamilyTree, document: InterchangeDocument) -> None:
        allowance = allowance_of_tree(tree, self._memberships.count_non_administrators(tree.id))
        usage = usage_with(self._measured_usage(tree, allowance), usage_of_document(document))
        ensure_usage_allowed(allowance, usage)

    def ensure_upload_within_allowance(self, tree: FamilyTree, upload_bytes: int) -> None:
        allowance = allowance_of_tree(tree, self._memberships.count_non_administrators(tree.id))
        ensure_upload_allowed(allowance, upload_bytes)

    def reading_limits_of(self, tree: FamilyTree) -> ReadingLimits:
        allowance = allowance_of_tree(tree, self._memberships.count_non_administrators(tree.id))
        return allowance.reading_limits()

    def find_sharing_refusal_of(self, tree: FamilyTree) -> FamilyTreeTooLargeToShare | None:
        return find_sharing_refusal(self._measured_usage(tree, MEMBER_ALLOWANCE))

    def _measured_usage(self, tree: FamilyTree, allowance: FamilyTreeAllowance) -> FamilyTreeUsage:
        return {measure: self._meter.usage(tree.id, measure) for measure in allowance.ceilings}
