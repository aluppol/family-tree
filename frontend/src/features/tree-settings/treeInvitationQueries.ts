import { type InfiniteData, type UseInfiniteQueryResult, type UseMutationResult, useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { cancelInvitation, fetchTreeInvitationPage, inviteRelative } from '../../api/treeInvitations';
import type { NewTreeInvitation, TreeInvitationPage } from '../../api/types';
import { refreshTreeInvitations, treeInvitationPagesKey } from '../../lib/queryKeys';

const TREE_INVITATION_PAGE_SIZE = 50;

export function useTreeInvitationPages(treeId: number): UseInfiniteQueryResult<InfiniteData<TreeInvitationPage, number>> {
  return useInfiniteQuery({
    queryKey: treeInvitationPagesKey(treeId),
    queryFn: ({ pageParam }) => fetchTreeInvitationPage(treeId, { offset: pageParam, limit: TREE_INVITATION_PAGE_SIZE }),
    initialPageParam: 0,
    getNextPageParam: (lastPage) => lastPage.next_offset ?? undefined,
  });
}

export function useInviteRelative(treeId: number): UseMutationResult<NewTreeInvitation, Error, void> {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn: () => inviteRelative(treeId), onSuccess: () => refreshTreeInvitations(queryClient, treeId) });
}

export function useCancelInvitation(treeId: number): UseMutationResult<void, Error, number> {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn: (invitationId) => cancelInvitation(treeId, invitationId), onSuccess: () => refreshTreeInvitations(queryClient, treeId) });
}
