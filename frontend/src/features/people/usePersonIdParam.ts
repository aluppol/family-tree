import { useParams } from 'react-router';
import { parseRouteId } from '../../routePaths';

export function usePersonIdParam(): number | null {
  const { personId } = useParams();
  return parseRouteId(personId);
}
