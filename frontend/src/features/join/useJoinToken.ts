import { useEffect, useState } from 'react';
import { clearJoinToken, findJoinToken } from '../../lib/joinToken';
import type { JoinInvitation } from './JoinView';
import { isJoinTokenNeeded } from './joinInvitation';

export function useJoinToken(): string | null {
  const [joinToken] = useState(findJoinToken);
  return joinToken;
}

export function useJoinTokenClearedOnceTheJoinEnds(joinInvitation: JoinInvitation): void {
  const isJoinTokenStillNeeded = isJoinTokenNeeded(joinInvitation);
  useEffect(() => {
    if (!isJoinTokenStillNeeded) {
      clearJoinToken();
    }
  }, [isJoinTokenStillNeeded]);
}
