import { type UseQueryResult, useQuery } from '@tanstack/react-query';
import { fetchTreeGraph } from '../../api/familyTrees';
import { treeGraphKey } from '../../api/queryCache';
import type { TreeGraph } from '../../api/types';

export function useTreeGraph(): UseQueryResult<TreeGraph> {
  return useQuery({ queryKey: treeGraphKey(), queryFn: fetchTreeGraph });
}
