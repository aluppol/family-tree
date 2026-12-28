import { type UseMutationResult, type UseQueryResult, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { fetchFamilyTreeOverview, fetchViewer, setHomePerson } from '../../api/familyTrees';
import { FAMILY_TREE_KEY, VIEWER_KEY } from '../../api/queryCache';
import type { FamilyTreeOverview, Viewer } from '../../api/types';

export function useViewer(): UseQueryResult<Viewer> {
  return useQuery({ queryKey: VIEWER_KEY, queryFn: fetchViewer, staleTime: Infinity });
}

export function useFamilyTreeOverview(): UseQueryResult<FamilyTreeOverview> {
  return useQuery({ queryKey: FAMILY_TREE_KEY, queryFn: fetchFamilyTreeOverview });
}

export function useSetHomePerson(): UseMutationResult<FamilyTreeOverview, Error, number> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: setHomePerson,
    onSuccess: (familyTreeOverview) => {
      queryClient.setQueryData(FAMILY_TREE_KEY, familyTreeOverview);
    },
  });
}
