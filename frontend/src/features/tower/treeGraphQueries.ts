import { type UseQueryResult, useQuery } from '@tanstack/react-query';
import { fetchTreeGraph } from '../../api/familyTrees';
import type { TreeGraph } from '../../api/types';
import { treeGraphKey } from '../../lib/queryKeys';

export function useTreeGraph(treeId: number): UseQueryResult<TreeGraph> {
  return useQuery({ queryKey: treeGraphKey(treeId), queryFn: () => fetchTreeGraph(treeId) });
}
