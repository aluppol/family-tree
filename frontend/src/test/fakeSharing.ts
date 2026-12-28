import type { NewTreeInvitation, PageQueryInput, Refusal, TreeInvitationForViewer, TreeInvitationPage, TreeMembershipForViewer, TreeMembershipOverview, Viewer } from '../api/types';
import { type FamilySeed, type InvitationSeed, type MemberSeed, invitationTokenOf } from './fixtures';

type SharingSeed = Pick<FamilySeed, 'members' | 'invitations' | 'isTooLargeToShare'>;

type PagePosition = Pick<TreeInvitationPage, 'count' | 'next_offset'>;

export const FAKE_CLOCK_TIMESTAMP = '2027-01-05T12:00:00Z';
const TREE_INVITATION_VALIDITY_MILLISECONDS = 7 * 24 * 60 * 60 * 1000;
const HAS_OTHER_MEMBERS: Refusal = { code: 'family_tree.has_other_members', message: 'Other members are in this family tree; remove them before you delete it.' };
const TOO_LARGE_TO_SHARE: Refusal = { code: 'family_tree.too_large_to_share', message: 'A shared family tree holds at most 2,000 people; this one holds more, so it cannot take new members.' };
const MEMBERSHIP_NOT_FOUND: Refusal = { code: 'tree_membership.not_found', message: 'This person is not a member of this family tree.' };
const MEMBERSHIP_NOT_BELOW: Refusal = { code: 'tree_membership.not_below_in_invite_chain', message: 'You can remove only the people you invited and the people they invited.' };
const CREATOR_MUST_HAND_OVER: Refusal = { code: 'tree_membership.creator_must_hand_over', message: "You are this family tree's creator; hand it to another member before you leave." };
const CREATOR_ONLY: Refusal = { code: 'tree_membership.creator_only', message: "Only this family tree's creator can hand it over." };
const SELF_HAND_OVER: Refusal = { code: 'tree_membership.self_hand_over', message: 'Pick another member to take this family tree over.' };
export const INVITATION_NOT_FOUND: Refusal = { code: 'tree_invitation.not_found', message: 'This invitation link is not valid. Ask for a new one.' };
const INVITATION_USED: Refusal = { code: 'tree_invitation.used', message: 'This invitation link has been used already. Ask for a new one.' };
const INVITATION_EXPIRED: Refusal = { code: 'tree_invitation.expired', message: 'This invitation link has expired. Ask for a new one.' };
const INVITATION_NOT_BELOW: Refusal = { code: 'tree_invitation.not_below_in_invite_chain', message: 'You can cancel only your own invitation links and those of the people you invited.' };

export class FakeTreeSharing {
  private memberships: MemberSeed[];
  private invitations: InvitationSeed[];
  private readonly isTooLargeToShare: boolean;
  private readonly nextId: () => number;

  constructor(seed: SharingSeed, nextId: () => number) {
    this.memberships = seed.members.map((member) => ({ ...member }));
    this.invitations = seed.invitations.map((invitation) => ({ ...invitation }));
    this.isTooLargeToShare = seed.isTooLargeToShare;
    this.nextId = nextId;
  }

  findMembershipOf(viewer: Viewer): MemberSeed | undefined {
    return this.memberships.find((membership) => membership.username === viewer.username);
  }

  memberFullNames(): (string | null)[] {
    return this.membershipsInJoinedOrder().map((membership) => membership.fullName);
  }

  membershipOverview(viewerMemberId: number, { offset, limit }: PageQueryInput): TreeMembershipOverview {
    const memberships = this.membershipsInJoinedOrder();
    const results = memberships.slice(offset, offset + limit).map((membership) => this.membershipForViewer(membership, viewerMemberId));
    const earliestOtherMemberId = memberships.find((membership) => membership.memberId !== viewerMemberId)?.memberId ?? null;
    return {
      ...pageOf(memberships.length, offset, limit),
      results,
      viewer_member_id: viewerMemberId,
      can_leave: this.findLeavingRefusal(viewerMemberId) === null,
      can_hand_over: earliestOtherMemberId !== null && this.findHandOverRefusal(viewerMemberId, earliestOtherMemberId) === null,
      can_delete: this.findDeletionRefusal() === null,
      invitation_refusal: this.findSharingRefusal(),
    };
  }

  invitationPage(viewerMemberId: number, { offset, limit }: PageQueryInput): TreeInvitationPage {
    const invitations = this.openInvitations().sort(byNewestFirst);
    return { ...pageOf(invitations.length, offset, limit), results: invitations.slice(offset, offset + limit).map((invitation) => this.invitationForViewer(invitation, viewerMemberId)) };
  }

  findSharingRefusal(): Refusal | null {
    return this.isTooLargeToShare ? TOO_LARGE_TO_SHARE : null;
  }

  inviteRelative(inviterId: number): NewTreeInvitation {
    const invitation: InvitationSeed = { invitationId: this.nextId(), inviterId, expiresAt: new Date(Date.parse(FAKE_CLOCK_TIMESTAMP) + TREE_INVITATION_VALIDITY_MILLISECONDS).toISOString(), acceptedAt: null };
    this.invitations.push(invitation);
    return { id: invitation.invitationId, token: invitationTokenOf(invitation.invitationId), expires_at: invitation.expiresAt };
  }

  findCancellingRefusal(viewerMemberId: number, invitationId: number): Refusal | null {
    const invitation = this.openInvitations().find((openInvitation) => openInvitation.invitationId === invitationId);
    if (invitation === undefined) {
      return INVITATION_NOT_FOUND;
    }
    return invitation.inviterId === viewerMemberId || this.isBelow(invitation.inviterId, viewerMemberId) ? null : INVITATION_NOT_BELOW;
  }

  cancelInvitation(invitationId: number): void {
    this.invitations = this.invitations.filter((invitation) => invitation.invitationId !== invitationId);
  }

  findRemovalRefusal(viewerMemberId: number, memberId: number): Refusal | null {
    if (this.findMembership(memberId) === undefined) {
      return MEMBERSHIP_NOT_FOUND;
    }
    return this.isBelow(memberId, viewerMemberId) ? null : MEMBERSHIP_NOT_BELOW;
  }

  findLeavingRefusal(viewerMemberId: number): Refusal | null {
    return this.isCreator(viewerMemberId) ? CREATOR_MUST_HAND_OVER : null;
  }

  endMembership(memberId: number): void {
    const inviterId = this.findMembership(memberId)?.inviterId ?? null;
    this.passInviteesOf(memberId, inviterId);
    this.invitations = this.invitations.filter((invitation) => invitation.inviterId !== memberId);
    this.memberships = this.memberships.filter((membership) => membership.memberId !== memberId);
  }

  findHandOverRefusal(viewerMemberId: number, memberId: number): Refusal | null {
    if (!this.isCreator(viewerMemberId)) {
      return CREATOR_ONLY;
    }
    if (memberId === viewerMemberId) {
      return SELF_HAND_OVER;
    }
    return this.findMembership(memberId) === undefined ? MEMBERSHIP_NOT_FOUND : null;
  }

  handOverAndLeave(viewerMemberId: number, memberId: number): void {
    this.passInviteesOf(viewerMemberId, memberId);
    this.endMembership(viewerMemberId);
    this.memberships = this.memberships.map((membership) => (membership.memberId === memberId ? { ...membership, inviterId: null } : membership));
  }

  findDeletionRefusal(): Refusal | null {
    return this.memberships.length > 1 ? HAS_OTHER_MEMBERS : null;
  }

  findInvitationOfToken(token: string): InvitationSeed | undefined {
    return this.invitations.find((invitation) => invitationTokenOf(invitation.invitationId) === token);
  }

  findJoiningRefusal(invitation: InvitationSeed): Refusal | null {
    if (invitation.acceptedAt !== null) {
      return INVITATION_USED;
    }
    return hasExpired(invitation) ? INVITATION_EXPIRED : null;
  }

  inviterFullNameOf(invitation: InvitationSeed): string | null {
    return this.findMembership(invitation.inviterId)?.fullName ?? null;
  }

  acceptInvitation(invitation: InvitationSeed, joiner: Pick<MemberSeed, 'memberId' | 'username' | 'fullName'>): void {
    this.memberships.push({ ...joiner, inviterId: invitation.inviterId, joinedAt: FAKE_CLOCK_TIMESTAMP });
    this.invitations = this.invitations.map((storedInvitation) => (storedInvitation.invitationId === invitation.invitationId ? { ...storedInvitation, acceptedAt: FAKE_CLOCK_TIMESTAMP } : storedInvitation));
  }

  private membershipsInJoinedOrder(): MemberSeed[] {
    return [...this.memberships].sort((first, second) => first.joinedAt.localeCompare(second.joinedAt) || first.memberId - second.memberId);
  }

  private membershipForViewer(membership: MemberSeed, viewerMemberId: number): TreeMembershipForViewer {
    return {
      member_id: membership.memberId,
      full_name: membership.fullName,
      joined_at: membership.joinedAt,
      inviter_id: membership.inviterId,
      can_be_removed: this.findRemovalRefusal(viewerMemberId, membership.memberId) === null,
    };
  }

  private openInvitations(): InvitationSeed[] {
    return this.invitations.filter((invitation) => invitation.acceptedAt === null && !hasExpired(invitation));
  }

  private invitationForViewer(invitation: InvitationSeed, viewerMemberId: number): TreeInvitationForViewer {
    return {
      id: invitation.invitationId,
      inviter_id: invitation.inviterId,
      inviter_full_name: this.inviterFullNameOf(invitation),
      expires_at: invitation.expiresAt,
      can_be_cancelled: this.findCancellingRefusal(viewerMemberId, invitation.invitationId) === null,
    };
  }

  private isBelow(memberId: number, aboveMemberId: number): boolean {
    let inviterId = this.findMembership(memberId)?.inviterId ?? null;
    while (inviterId !== null && inviterId !== aboveMemberId) {
      inviterId = this.findMembership(inviterId)?.inviterId ?? null;
    }
    return inviterId === aboveMemberId;
  }

  private findMembership(memberId: number): MemberSeed | undefined {
    return this.memberships.find((membership) => membership.memberId === memberId);
  }

  private isCreator(memberId: number): boolean {
    return this.findMembership(memberId)?.inviterId === null;
  }

  private passInviteesOf(memberId: number, newInviterId: number | null): void {
    this.memberships = this.memberships.map((membership) => (membership.inviterId === memberId && membership.memberId !== newInviterId ? { ...membership, inviterId: newInviterId } : membership));
  }
}

function pageOf(count: number, offset: number, limit: number): PagePosition {
  return { count, next_offset: offset + limit < count ? offset + limit : null };
}

function hasExpired(invitation: InvitationSeed): boolean {
  return Date.parse(invitation.expiresAt) <= Date.parse(FAKE_CLOCK_TIMESTAMP);
}

function byNewestFirst(first: InvitationSeed, second: InvitationSeed): number {
  return second.expiresAt.localeCompare(first.expiresAt) || second.invitationId - first.invitationId;
}
