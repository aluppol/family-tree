import { useNavigate } from 'react-router';
import type { AcceptedTreeInvitation } from '../../api/types';
import { clearJoinToken } from '../../lib/joinToken';
import { treeHomePath } from '../../routePaths';
import { useAcceptTreeInvitation } from './joinQueries';

export interface TreeInvitationJoin {
  isJoining: boolean;
  error: Error | null;
  onJoin: () => void;
}

export function useTreeInvitationJoin(joinToken: string): TreeInvitationJoin {
  const navigate = useNavigate();
  const acceptTreeInvitation = useAcceptTreeInvitation();
  const isJoining = acceptTreeInvitation.isPending || acceptTreeInvitation.isSuccess;
  function handleJoin(): void {
    if (!isJoining) {
      acceptTreeInvitation.mutate(joinToken, { onSuccess: openTheJoinedTree });
    }
  }
  function openTheJoinedTree({ tree_id: treeId }: AcceptedTreeInvitation): void {
    clearJoinToken();
    void navigate(treeHomePath(treeId), { replace: true });
  }
  return { isJoining, error: acceptTreeInvitation.error, onJoin: handleJoin };
}
