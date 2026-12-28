import { type UseMutationResult, type UseQueryResult, useMutation, useQuery } from '@tanstack/react-query';
import { acceptInvitation, lookUpInvitation } from '../../api/treeInvitations';
import type { AcceptedTreeInvitation, TreeInvitationPreview } from '../../api/types';
import { treeInvitationPreviewKey } from '../../lib/queryKeys';

export function useTreeInvitationPreview(joinToken: string): UseQueryResult<TreeInvitationPreview> {
  return useQuery({ queryKey: treeInvitationPreviewKey(joinToken), queryFn: () => lookUpInvitation(joinToken), gcTime: 0 });
}

export function useAcceptTreeInvitation(): UseMutationResult<AcceptedTreeInvitation, Error, string> {
  return useMutation({ mutationFn: acceptInvitation });
}
