import { useState } from 'react';
import { useNavigate } from 'react-router';
import { ClientRejection } from '../../api/errorKind';
import { FAMILY_TREES_PATH } from '../../routePaths';
import { useHandOverFamilyTree } from './treeMembershipQueries';

export const NO_NEW_CREATOR = '';

export interface HandOverChoice {
  newCreatorId: string;
  error: unknown;
  isPending: boolean;
  onNewCreatorChange: (memberId: string) => void;
  onConfirm: () => void;
}

export function useHandOverChoice(treeId: number): HandOverChoice {
  const navigate = useNavigate();
  const handOverFamilyTree = useHandOverFamilyTree(treeId);
  const [newCreatorId, setNewCreatorId] = useState(NO_NEW_CREATOR);
  const [newCreatorRejection, setNewCreatorRejection] = useState<ClientRejection | null>(null);
  function handleNewCreatorChange(memberId: string): void {
    setNewCreatorId(memberId);
    setNewCreatorRejection(null);
  }
  function handleConfirm(): void {
    if (newCreatorId === NO_NEW_CREATOR) {
      setNewCreatorRejection(new ClientRejection('treeSettings.newCreatorRequired'));
      return;
    }
    handOverFamilyTree.mutate({ member_id: Number(newCreatorId) }, { onSuccess: () => void navigate(FAMILY_TREES_PATH, { replace: true }) });
  }
  return { newCreatorId, error: newCreatorRejection ?? handOverFamilyTree.error, isPending: handOverFamilyTree.isPending, onNewCreatorChange: handleNewCreatorChange, onConfirm: handleConfirm };
}
