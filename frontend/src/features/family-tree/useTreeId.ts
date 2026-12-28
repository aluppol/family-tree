import { useParams } from 'react-router';
import { parseRouteId } from '../../routePaths';

export function useTreeId(): number {
  const treeId = useTreeIdOrNull();
  if (treeId === null) {
    throw new Error('useTreeId() runs only on the pages under /trees/:treeId.');
  }
  return treeId;
}

export function useTreeIdOrNull(): number | null {
  const { treeId } = useParams();
  return parseRouteId(treeId);
}
