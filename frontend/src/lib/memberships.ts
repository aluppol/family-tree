import type { TreeMembershipForViewer } from '../api/types';

export function isViewerMembership(membership: TreeMembershipForViewer, viewerMemberId: number): boolean {
  return membership.member_id === viewerMemberId;
}
