import { type InfiniteData, type UseInfiniteQueryResult, type UseMutationResult, useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { fetchTreeMembershipOverview, handOverFamilyTree, leaveFamilyTree, removeMember } from '../../api/treeMemberships';
import type { HandOverInput, TreeMembershipOverview } from '../../api/types';
import { markFamilyTreeGone, refreshTreeSharing, treeMembershipPagesKey } from '../../lib/queryKeys';

const TREE_MEMBERSHIP_PAGE_SIZE = 50;

export function useTreeMembershipPages(treeId: number): UseInfiniteQueryResult<InfiniteData<TreeMembershipOverview, number>> {
  return useInfiniteQuery({
    queryKey: treeMembershipPagesKey(treeId),
    queryFn: ({ pageParam }) => fetchTreeMembershipOverview(treeId, { offset: pageParam, limit: TREE_MEMBERSHIP_PAGE_SIZE }),
    initialPageParam: 0,
    getNextPageParam: (lastPage) => lastPage.next_offset ?? undefined,
  });
}

export function useRemoveMember(treeId: number): UseMutationResult<void, Error, number> {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn: (memberId) => removeMember(treeId, memberId), onSuccess: () => refreshTreeSharing(queryClient, treeId) });
}

export function useLeaveFamilyTree(treeId: number): UseMutationResult<void, Error, void> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => leaveFamilyTree(treeId),
    onSuccess: () => {
      markFamilyTreeGone(queryClient, treeId);
    },
  });
}

export function useHandOverFamilyTree(treeId: number): UseMutationResult<void, Error, HandOverInput> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (handOverInput) => handOverFamilyTree(treeId, handOverInput),
    onSuccess: () => {
      markFamilyTreeGone(queryClient, treeId);
    },
  });
}
