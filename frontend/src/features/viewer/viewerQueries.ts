import { type UseQueryResult, useQuery } from '@tanstack/react-query';
import type { Viewer } from '../../api/types';
import { fetchViewer } from '../../api/viewer';
import { VIEWER_KEY } from '../../lib/queryKeys';

export function useViewer(): UseQueryResult<Viewer> {
  return useQuery({ queryKey: VIEWER_KEY, queryFn: fetchViewer, staleTime: Infinity });
}
