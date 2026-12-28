from collections.abc import Mapping

from family_tree.domain.errors import NotBelowInInviteChain
from family_tree.domain.family_trees import (
    FamilyTree,
    FamilyTreeName,
    Principal,
    ensure_has_own_account,
    family_tree_not_found,
    sandbox_key_of,
)
from family_tree.domain.identifiers import MemberId, TreeId
from family_tree.domain.members import InactivityPeriod
from family_tree.domain.memberships import (
    find_deletion_refusal,
    find_hand_over_pick_refusal,
    find_hand_over_refusal,
    find_leaving_refusal,
    find_start_limit_refusal,
    find_start_refusal,
)
from family_tree.domain.ports import (
    FamilyTreeRepository,
    MemberRepository,
    TreeInvitationRepository,
    TreeMembershipRepository,
    UnitOfWork,
)
from family_tree.domain.read_models import (
    FamilyTreeChoice,
    FamilyTreeSummaryPage,
    PageQuery,
    TreeMembershipOverview,
)
from family_tree.domain.services.family_trees import FamilyTreeService

NO_FAMILY_TREES = FamilyTreeSummaryPage(total=0, trees=())


class TreeMembershipService:
    def __init__(
        self,
        *,
        unit_of_work: UnitOfWork,
        family_tree_service: FamilyTreeService,
        trees: FamilyTreeRepository,
        memberships: TreeMembershipRepository,
        members: MemberRepository,
        invitations: TreeInvitationRepository,
    ) -> None:
        self._unit_of_work = unit_of_work
        self._family_tree_service = family_tree_service
        self._trees = trees
        self._memberships = memberships
        self._members = members
        self._invitations = invitations

    def family_tree_choice(self, principal: Principal, query: PageQuery) -> FamilyTreeChoice:
        if not principal.is_member():
            return self._sandbox_choice(principal)
        member = self._members.find_by_subject(principal.subject)
        if member is None:
            return FamilyTreeChoice(
                page=NO_FAMILY_TREES, last_opened_tree_id=None, start_refusal=find_start_refusal(principal, 0)
            )
        page = self._trees.list_trees_of(member.id, query)
        return FamilyTreeChoice(
            page=page,
            last_opened_tree_id=self._memberships.find_last_opened_tree_id(member.id),
            start_refusal=find_start_refusal(principal, page.total),
        )

    def start_family_tree(self, principal: Principal, name: FamilyTreeName) -> FamilyTree:
        ensure_has_own_account(principal)
        with self._unit_of_work:
            self._members.add_if_missing(principal)
            member = self._members.get_by_subject(principal.subject)
            self._members.lock(member.id)
            refusal = find_start_limit_refusal(principal, self._memberships.count_trees_of(member.id))
            if refusal is not None:
                raise refusal
            tree = self._trees.add_tree(name)
            self._memberships.add_membership(tree.id, member.id, inviter_id=None, home_person_id=None)
            self._unit_of_work.commit()
        return tree

    def delete_family_tree_with_everything_in_it(self, principal: Principal, tree_id: TreeId) -> None:
        tree = self._family_tree_service.tree_of(principal, tree_id)
        ensure_has_own_account(principal)
        member = self._members.get_by_subject(principal.subject)
        with self._unit_of_work:
            self._trees.lock_for_deletion(tree.id)
            membership = self._memberships.find_membership(tree.id, member.id)
            if membership is None:
                raise family_tree_not_found()
            other_member_count = self._memberships.count_other_members(tree.id, member.id)
            refusal = find_deletion_refusal(membership, other_member_count)
            if refusal is not None:
                raise refusal
            self._trees.delete_tree_with_everything_in_it(tree.id)
            self._unit_of_work.commit()

    def membership_overview(
        self, principal: Principal, tree_id: TreeId, query: PageQuery
    ) -> TreeMembershipOverview:
        tree = self._family_tree_service.tree_of(principal, tree_id)
        ensure_has_own_account(principal)
        member = self._members.get_by_subject(principal.subject)
        viewer_membership = self._memberships.get_membership(tree.id, member.id)
        first_other_membership = self._memberships.find_first_other_membership(tree.id, member.id)
        other_member_count = self._memberships.count_other_members(tree.id, member.id)
        return TreeMembershipOverview(
            page=self._memberships.list_memberships(tree.id, member.id, query),
            viewer_member_id=member.id,
            can_leave=find_leaving_refusal(viewer_membership) is None,
            can_hand_over=find_hand_over_refusal(viewer_membership, first_other_membership) is None,
            can_delete=find_deletion_refusal(viewer_membership, other_member_count) is None,
            invitation_refusal=self._family_tree_service.find_sharing_refusal_of(tree),
        )

    def remove_member(self, principal: Principal, tree_id: TreeId, member_id: MemberId) -> None:
        tree = self._family_tree_service.tree_of(principal, tree_id)
        ensure_has_own_account(principal)
        remover = self._members.get_by_subject(principal.subject)
        with self._unit_of_work:
            self._family_tree_service.lock(tree)
            if self._memberships.find_membership(tree.id, remover.id) is None:
                raise family_tree_not_found()
            self._memberships.get_membership(tree.id, member_id)
            self._ensure_below_remover(tree.id, member_id, remover.id)
            self._end_membership(tree.id, member_id)
            self._unit_of_work.commit()

    def leave_family_tree(self, principal: Principal, tree_id: TreeId) -> None:
        tree = self._family_tree_service.tree_of(principal, tree_id)
        ensure_has_own_account(principal)
        member = self._members.get_by_subject(principal.subject)
        with self._unit_of_work:
            self._family_tree_service.lock(tree)
            membership = self._memberships.find_membership(tree.id, member.id)
            if membership is None:
                raise family_tree_not_found()
            refusal = find_leaving_refusal(membership)
            if refusal is not None:
                raise refusal
            self._end_membership(tree.id, member.id)
            self._unit_of_work.commit()

    def hand_over_and_leave(self, principal: Principal, tree_id: TreeId, new_creator_id: MemberId) -> None:
        tree = self._family_tree_service.tree_of(principal, tree_id)
        ensure_has_own_account(principal)
        member = self._members.get_by_subject(principal.subject)
        with self._unit_of_work:
            self._family_tree_service.lock(tree)
            handing_member = self._memberships.find_membership(tree.id, member.id)
            if handing_member is None:
                raise family_tree_not_found()
            refusal = find_hand_over_refusal(
                handing_member, self._memberships.find_membership(tree.id, new_creator_id)
            )
            if refusal is not None:
                raise refusal
            self._hand_over(tree.id, member.id, new_creator_id)
            self._unit_of_work.commit()

    def remove_inactive_members_and_abandoned_trees(self, period: InactivityPeriod) -> None:
        with self._unit_of_work:
            self._members.lock_inactive_members(period)
            self._trees.lock_trees_of_inactive_members(period)
            self._trees.delete_abandoned_trees_with_everything_in_them(period)
            self._memberships.pass_invitees_of_inactive_members_up(period)
            self._invitations.delete_invitations_of_inactive_members(period)
            self._memberships.delete_memberships_of_inactive_members(period)
            self._members.delete_inactive_members_without_trees(period)
            self._unit_of_work.commit()

    def remove_member_account(
        self, member_id: MemberId, new_creator_id_by_tree_id: Mapping[TreeId, MemberId]
    ) -> None:
        with self._unit_of_work:
            self._members.lock(member_id)
            self._trees.lock_trees_of_member(member_id)
            shared_trees = self._memberships.list_shared_trees_created_by(member_id)
            refusal = find_hand_over_pick_refusal(shared_trees, new_creator_id_by_tree_id)
            if refusal is not None:
                raise refusal
            for shared_tree in shared_trees:
                self._hand_over(
                    shared_tree.tree.id, member_id, new_creator_id_by_tree_id[shared_tree.tree.id]
                )
            self._trees.delete_trees_whose_only_member_is(member_id)
            self._memberships.pass_invitees_of_member_up(member_id)
            self._invitations.delete_invitations_of_member(member_id)
            self._memberships.delete_memberships_of_member(member_id)
            self._members.delete(member_id)
            self._unit_of_work.commit()

    def _sandbox_choice(self, principal: Principal) -> FamilyTreeChoice:
        page = self._trees.list_sandbox_of(sandbox_key_of(principal))
        return FamilyTreeChoice(
            page=page,
            last_opened_tree_id=_sandbox_id_of(page),
            start_refusal=find_start_refusal(principal, page.total),
        )

    def _ensure_below_remover(self, tree_id: TreeId, removed_id: MemberId, remover_id: MemberId) -> None:
        if not self._memberships.is_below_in_invite_chain(tree_id, removed_id, remover_id):
            raise NotBelowInInviteChain(
                "tree_membership.not_below_in_invite_chain",
                "You can remove only the people you invited and the people they invited.",
            )

    def _end_membership(self, tree_id: TreeId, member_id: MemberId) -> None:
        self._memberships.pass_invitees_up(tree_id, member_id)
        self._invitations.delete_invitations_of(tree_id, member_id)
        self._memberships.delete_membership(tree_id, member_id)

    def _hand_over(self, tree_id: TreeId, creator_id: MemberId, new_creator_id: MemberId) -> None:
        self._memberships.pass_other_invitees(tree_id, from_member_id=creator_id, to_member_id=new_creator_id)
        self._invitations.delete_invitations_of(tree_id, creator_id)
        self._memberships.delete_membership(tree_id, creator_id)
        self._memberships.make_creator(tree_id, new_creator_id)


def _sandbox_id_of(page: FamilyTreeSummaryPage) -> TreeId | None:
    return next((summary.tree.id for summary in page.trees), None)
