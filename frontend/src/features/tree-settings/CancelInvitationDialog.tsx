import type { ReactElement } from 'react';
import type { FamilyTreeOverview, TreeInvitationForViewer } from '../../api/types';
import { ConfirmDialog } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import { memberNameOf } from '../../lib/memberNames';
import { useCancelInvitation } from './treeInvitationQueries';

export interface CancelInvitationDialogProps {
  familyTreeOverview: FamilyTreeOverview;
  invitation: TreeInvitationForViewer;
  onClose: () => void;
}

export function CancelInvitationDialog({ familyTreeOverview, invitation, onClose }: CancelInvitationDialogProps): ReactElement {
  const t = useT();
  const cancelInvitation = useCancelInvitation(familyTreeOverview.id);
  function handleConfirm(): void {
    cancelInvitation.mutate(invitation.id, { onSuccess: onClose });
  }
  return (
    <ConfirmDialog isOpen title={t('treeSettings.cancelTitle')} confirmLabel={t('treeSettings.cancelConfirm')} onConfirm={handleConfirm} onCancel={onClose} isPending={cancelInvitation.isPending} error={cancelInvitation.error}>
      <p>{t('treeSettings.cancelMessage', { inviter: memberNameOf(invitation.inviter_full_name, t) })}</p>
    </ConfirmDialog>
  );
}
