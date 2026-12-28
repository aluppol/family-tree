from family_tree.domain.errors import FamilyTreeTooLargeToShare, NotBelowInInviteChain, TreeLimitReached
from family_tree.domain.family_trees import (
    Principal,
    ensure_has_own_account,
    ensure_has_own_account_to_join,
    family_tree_not_found,
)
from family_tree.domain.identifiers import MemberId, TreeId, TreeInvitationId
from family_tree.domain.members import Member
from family_tree.domain.memberships import find_join_limit_refusal
from family_tree.domain.ports import (
    FamilyTreeRepository,
    MemberRepository,
    PersonRepository,
    TreeInvitationRepository,
    TreeMembershipRepository,
    UnitOfWork,
)
from family_tree.domain.read_models import PageQuery, TreeInvitationPage
from family_tree.domain.services.family_trees import FamilyTreeService
from family_tree.domain.tree_invitations import (
    NewTreeInvitation,
    TreeInvitation,
    TreeInvitationPreview,
    TreeInvitationToken,
    ensure_tree_invitation_open,
    generate_tree_invitation_token,
    tree_invitation_not_found,
)


class TreeInvitationService:
    def __init__(
        self,
        *,
        unit_of_work: UnitOfWork,
        family_tree_service: FamilyTreeService,
        trees: FamilyTreeRepository,
        memberships: TreeMembershipRepository,
        members: MemberRepository,
        invitations: TreeInvitationRepository,
        people: PersonRepository,
    ) -> None:
        self._unit_of_work = unit_of_work
        self._family_tree_service = family_tree_service
        self._trees = trees
        self._memberships = memberships
        self._members = members
        self._invitations = invitations
        self._people = people

    def invite_relative(self, principal: Principal, tree_id: TreeId) -> NewTreeInvitation:
        tree = self._family_tree_service.tree_of(principal, tree_id)
        ensure_has_own_account(principal)
        inviter = self._members.get_by_subject(principal.subject)
        with self._unit_of_work:
            self._family_tree_service.lock(tree)
            if self._memberships.find_membership(tree.id, inviter.id) is None:
                raise family_tree_not_found()
            refusal = self._family_tree_service.find_sharing_refusal_of(tree)
            if refusal is not None:
                raise refusal
            token = generate_tree_invitation_token()
            invitation = self._invitations.add_invitation(tree.id, inviter.id, token.digest())
            self._unit_of_work.commit()
        return NewTreeInvitation(invitation=invitation, token=token)

    def open_invitations(self, principal: Principal, tree_id: TreeId, query: PageQuery) -> TreeInvitationPage:
        tree = self._family_tree_service.tree_of(principal, tree_id)
        ensure_has_own_account(principal)
        viewer = self._members.get_by_subject(principal.subject)
        return self._invitations.list_open_invitations(tree.id, viewer.id, query)

    def cancel_invitation(
        self, principal: Principal, tree_id: TreeId, invitation_id: TreeInvitationId
    ) -> None:
        tree = self._family_tree_service.tree_of(principal, tree_id)
        ensure_has_own_account(principal)
        canceller = self._members.get_by_subject(principal.subject)
        with self._unit_of_work:
            self._family_tree_service.lock(tree)
            if self._memberships.find_membership(tree.id, canceller.id) is None:
                raise family_tree_not_found()
            invitation = self._invitations.find_open_invitation(tree.id, invitation_id)
            if invitation is None:
                raise tree_invitation_not_found()
            self._ensure_below_canceller(invitation, canceller.id)
            self._invitations.delete_invitation(invitation.id)
            self._unit_of_work.commit()

    def preview_invitation(self, principal: Principal, token: TreeInvitationToken) -> TreeInvitationPreview:
        ensure_has_own_account_to_join(principal)
        invitation = self._invitations.get_by_digest(token.digest())
        joiner = self._members.find_by_subject(principal.subject)
        tree = self._trees.get(invitation.tree_id)
        is_member = self._is_member_of_its_tree(invitation, joiner)
        join_refusal: TreeLimitReached | FamilyTreeTooLargeToShare | None = None
        if not is_member:
            ensure_tree_invitation_open(invitation)
            join_refusal = find_join_limit_refusal(
                principal, self._count_trees_of(joiner)
            ) or self._family_tree_service.find_sharing_refusal_of(tree)
        return TreeInvitationPreview(
            tree=tree,
            inviter=self._members.get(invitation.inviter_id),
            people_count=self._people.count(tree.id),
            invitation=invitation,
            is_member=is_member,
            join_refusal=join_refusal,
        )

    def accept_invitation(self, principal: Principal, token: TreeInvitationToken) -> TreeId:
        ensure_has_own_account_to_join(principal)
        with self._unit_of_work:
            self._members.add_if_missing(principal)
            joiner = self._members.get_by_subject(principal.subject)
            self._members.lock(joiner.id)
            tree_id = self._invitations.get_by_digest(token.digest()).tree_id
            self._trees.lock(tree_id)
            if self._memberships.find_membership(tree_id, joiner.id) is None:
                invitation = self._invitations.get_by_digest(token.digest())
                ensure_tree_invitation_open(invitation)
                refusal = find_join_limit_refusal(
                    principal, self._memberships.count_trees_of(joiner.id)
                ) or self._family_tree_service.find_sharing_refusal_of(self._trees.get(tree_id))
                if refusal is not None:
                    raise refusal
                self._join(joiner, invitation)
            self._unit_of_work.commit()
        return tree_id

    def _ensure_below_canceller(self, invitation: TreeInvitation, canceller_id: MemberId) -> None:
        if invitation.inviter_id == canceller_id:
            return
        if not self._memberships.is_below_in_invite_chain(
            invitation.tree_id, invitation.inviter_id, canceller_id
        ):
            raise NotBelowInInviteChain(
                "tree_invitation.not_below_in_invite_chain",
                "You can cancel only your own invitation links and those of the people you invited.",
            )

    def _is_member_of_its_tree(self, invitation: TreeInvitation, joiner: Member | None) -> bool:
        return (
            joiner is not None
            and self._memberships.find_membership(invitation.tree_id, joiner.id) is not None
        )

    def _count_trees_of(self, joiner: Member | None) -> int:
        return 0 if joiner is None else self._memberships.count_trees_of(joiner.id)

    def _join(self, joiner: Member, invitation: TreeInvitation) -> None:
        inviter_membership = self._memberships.get_membership(invitation.tree_id, invitation.inviter_id)
        self._memberships.add_membership(
            invitation.tree_id,
            joiner.id,
            inviter_id=invitation.inviter_id,
            home_person_id=inviter_membership.home_person_id,
        )
        self._invitations.mark_used(invitation.id)
