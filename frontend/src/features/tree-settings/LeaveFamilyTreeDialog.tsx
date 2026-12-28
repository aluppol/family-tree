import type { ReactElement } from 'react';
import { useNavigate } from 'react-router';
import type { FamilyTreeOverview } from '../../api/types';
import { ConfirmDialog } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import { FAMILY_TREES_PATH } from '../../routePaths';
import { useLeaveFamilyTree } from './treeMembershipQueries';

export interface LeaveFamilyTreeDialogProps {
  familyTreeOverview: FamilyTreeOverview;
  onClose: () => void;
}

export function LeaveFamilyTreeDialog({ familyTreeOverview, onClose }: LeaveFamilyTreeDialogProps): ReactElement {
  const t = useT();
  const navigate = useNavigate();
  const leaveFamilyTree = useLeaveFamilyTree(familyTreeOverview.id);
  function handleConfirm(): void {
    leaveFamilyTree.mutate(undefined, { onSuccess: () => void navigate(FAMILY_TREES_PATH, { replace: true }) });
  }
  return (
    <ConfirmDialog isOpen title={t('treeSettings.leaveTitle', { tree: familyTreeOverview.name })} confirmLabel={t('treeSettings.leaveConfirm')} onConfirm={handleConfirm} onCancel={onClose} isPending={leaveFamilyTree.isPending} error={leaveFamilyTree.error}>
      <p>{t('treeSettings.leaveMessage')}</p>
    </ConfirmDialog>
  );
}
