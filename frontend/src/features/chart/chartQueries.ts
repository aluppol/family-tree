import { type UseQueryResult, useQuery } from '@tanstack/react-query';
import { type FamilyChartRequest, fetchFamilyChart } from '../../api/chart';
import type { FamilyChart } from '../../api/types';
import { chartKey } from '../../lib/queryKeys';

export function useFamilyChart(treeId: number, request: FamilyChartRequest): UseQueryResult<FamilyChart> {
  return useQuery({
    queryKey: chartKey(treeId, request.personId),
    queryFn: () => fetchFamilyChart(treeId, request),
  });
}
