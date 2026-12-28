import type { ReactElement } from 'react';
import type { FamilyTreeOverview, TreeMembershipForViewer } from '../../api/types';
import { ConfirmDialog, SelectField, type SelectOption } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import type { Translate } from '../../i18n/translate';
import { memberNameOf } from '../../lib/memberNames';
import { NO_NEW_CREATOR, useHandOverChoice } from './useHandOverChoice';

export interface HandOverDialogProps {
  familyTreeOverview: FamilyTreeOverview;
  otherMemberships: readonly TreeMembershipForViewer[];
  onClose: () => void;
}

export function HandOverDialog({ familyTreeOverview, otherMemberships, onClose }: HandOverDialogProps): ReactElement {
  const t = useT();
  const handOverChoice = useHandOverChoice(familyTreeOverview.id);
  return (
    <ConfirmDialog isOpen title={t('treeSettings.handOverTitle', { tree: familyTreeOverview.name })} confirmLabel={t('treeSettings.handOverConfirm')} onConfirm={handOverChoice.onConfirm} onCancel={onClose} isPending={handOverChoice.isPending} error={handOverChoice.error}>
      <p>{t('treeSettings.handOverMessage')}</p>
      <SelectField label={t('treeSettings.newCreatorLabel')} options={newCreatorOptionsOf(otherMemberships, t)} value={handOverChoice.newCreatorId} onValueChange={handOverChoice.onNewCreatorChange} />
    </ConfirmDialog>
  );
}

function newCreatorOptionsOf(otherMemberships: readonly TreeMembershipForViewer[], t: Translate): SelectOption<string>[] {
  const memberOptions = otherMemberships.map((membership) => ({ value: String(membership.member_id), label: memberNameOf(membership.full_name, t) }));
  return [{ value: NO_NEW_CREATOR, label: t('treeSettings.chooseMember') }, ...memberOptions];
}
