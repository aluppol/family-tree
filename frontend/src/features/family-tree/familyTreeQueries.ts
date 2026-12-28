import { type InfiniteData, type UseInfiniteQueryResult, type UseMutationResult, type UseQueryResult, skipToken, useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { deleteFamilyTree, fetchFamilyTreeChoice, fetchFamilyTreeOverview, renameFamilyTree, setHomePerson, startFamilyTree } from '../../api/familyTrees';
import type { FamilyTreeChoice, FamilyTreeNameInput, FamilyTreeOverview, PageQueryInput } from '../../api/types';
import { familyTreeChoiceKey, familyTreeChoicePagesKey, familyTreeKey, markFamilyTreeGone } from '../../lib/queryKeys';

const FAMILY_TREES_PAGE_SIZE = 50;
const FIRST_PAGE_OF_FAMILY_TREES: PageQueryInput = { offset: 0, limit: FAMILY_TREES_PAGE_SIZE };

export function useFamilyTreeChoice(): UseQueryResult<FamilyTreeChoice> {
  return useQuery({ queryKey: familyTreeChoiceKey(FIRST_PAGE_OF_FAMILY_TREES), queryFn: () => fetchFamilyTreeChoice(FIRST_PAGE_OF_FAMILY_TREES), gcTime: 0 });
}

export function useFamilyTreeChoicePages(): UseInfiniteQueryResult<InfiniteData<FamilyTreeChoice, number>> {
  return useInfiniteQuery({
    queryKey: familyTreeChoicePagesKey(),
    queryFn: ({ pageParam }) => fetchFamilyTreeChoice({ offset: pageParam, limit: FAMILY_TREES_PAGE_SIZE }),
    initialPageParam: 0,
    getNextPageParam: (lastPage) => lastPage.next_offset ?? undefined,
    staleTime: 0,
  });
}

export function useStartFamilyTree(): UseMutationResult<FamilyTreeOverview, Error, FamilyTreeNameInput> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: startFamilyTree,
    onSuccess: (familyTreeOverview) => {
      queryClient.setQueryData(familyTreeKey(familyTreeOverview.id), familyTreeOverview);
    },
  });
}

export function useFamilyTreeOverview(treeId: number | null): UseQueryResult<FamilyTreeOverview> {
  return useQuery({ queryKey: familyTreeKey(treeId), queryFn: treeId === null ? skipToken : () => fetchFamilyTreeOverview(treeId), staleTime: 0 });
}

export function useRenameFamilyTree(treeId: number): UseMutationResult<FamilyTreeOverview, Error, FamilyTreeNameInput> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (familyTreeNameInput) => renameFamilyTree(treeId, familyTreeNameInput),
    onSuccess: (familyTreeOverview) => {
      queryClient.setQueryData(familyTreeKey(treeId), familyTreeOverview);
    },
  });
}

export function useDeleteFamilyTree(treeId: number): UseMutationResult<void, Error, void> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => deleteFamilyTree(treeId),
    onSuccess: () => {
      markFamilyTreeGone(queryClient, treeId);
    },
  });
}

export function useSetHomePerson(treeId: number): UseMutationResult<FamilyTreeOverview, Error, number> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (personId) => setHomePerson(treeId, personId),
    onSuccess: (familyTreeOverview) => {
      queryClient.setQueryData(familyTreeKey(treeId), familyTreeOverview);
    },
  });
}
