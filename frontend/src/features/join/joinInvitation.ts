import type { UseQueryResult } from '@tanstack/react-query';
import { ApiError } from '../../api/client';
import { errorKindOf, isRetryable } from '../../api/errorKind';
import type { TreeInvitationPreview } from '../../api/types';
import type { JoinEnding, JoinInvitation } from './JoinView';
import type { TreeInvitationJoin } from './useTreeInvitationJoin';

const OWN_ACCOUNT_NEEDED_CODE = 'tree_invitation.needs_account';

export function joinInvitationOf(treeInvitationPreview: UseQueryResult<TreeInvitationPreview>, treeInvitationJoin: TreeInvitationJoin): JoinInvitation {
  const joinEnding = findJoinEndingOf(treeInvitationJoin.error) ?? findJoinEndingOf(treeInvitationPreview.error);
  if (joinEnding !== null) {
    return joinEnding;
  }
  if (treeInvitationPreview.isPending) {
    return { status: 'opening' };
  }
  if (treeInvitationPreview.isError) {
    return { status: 'opening-failed', error: treeInvitationPreview.error, onRetry: () => void treeInvitationPreview.refetch() };
  }
  return previewedJoinInvitationOf(treeInvitationPreview.data, treeInvitationJoin);
}

export function isJoinTokenNeeded(joinInvitation: JoinInvitation): boolean {
  switch (joinInvitation.status) {
    case 'opening':
    case 'joinable':
    case 'needs-own-account':
    case 'session-ended':
      return true;
    case 'opening-failed':
    case 'join-failed':
    case 'already-member':
    case 'cannot-join':
    case 'refused':
    case 'no-token':
      return false;
  }
}

function findJoinEndingOf(error: Error | null): JoinEnding | null {
  if (error === null || isRetryable(error)) {
    return null;
  }
  if (errorKindOf(error) === 'session-ended') {
    return { status: 'session-ended' };
  }
  return isOwnAccountNeeded(error) ? { status: 'needs-own-account', refusal: error } : { status: 'refused', refusal: error };
}

function isOwnAccountNeeded(error: Error): boolean {
  return error instanceof ApiError && error.code === OWN_ACCOUNT_NEEDED_CODE;
}

function previewedJoinInvitationOf(preview: TreeInvitationPreview, join: TreeInvitationJoin): JoinInvitation {
  if (preview.is_member) {
    return { status: 'already-member', preview };
  }
  if (preview.join_refusal !== null) {
    return { status: 'cannot-join', preview, joinRefusal: preview.join_refusal };
  }
  return { status: join.error === null ? 'joinable' : 'join-failed', preview, join };
}
