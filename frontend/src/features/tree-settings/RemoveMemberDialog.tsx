import type { ReactElement } from 'react';
import type { FamilyTreeOverview, TreeMembershipForViewer } from '../../api/types';
import { ConfirmDialog } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import { memberNameOf } from '../../lib/memberNames';
import { useRemoveMember } from './treeMembershipQueries';

export interface RemoveMemberDialogProps {
  familyTreeOverview: FamilyTreeOverview;
  membership: TreeMembershipForViewer;
  onClose: () => void;
}

export function RemoveMemberDialog({ familyTreeOverview, membership, onClose }: RemoveMemberDialogProps): ReactElement {
  const t = useT();
  const removeMember = useRemoveMember(familyTreeOverview.id);
  const memberName = memberNameOf(membership.full_name, t);
  function handleConfirm(): void {
    removeMember.mutate(membership.member_id, { onSuccess: onClose });
  }
  return (
    <ConfirmDialog isOpen title={t('treeSettings.removeTitle', { member: memberName })} confirmLabel={t('treeSettings.removeConfirm')} onConfirm={handleConfirm} onCancel={onClose} isPending={removeMember.isPending} error={removeMember.error}>
      <p>{t('treeSettings.removeMessage', { member: memberName, tree: familyTreeOverview.name })}</p>
    </ConfirmDialog>
  );
}
