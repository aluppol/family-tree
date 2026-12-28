import type { ReactElement } from 'react';
import type { Refusal } from '../../api/types';
import { Dialog, DialogFormActions } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import { StartFamilyTreeForm, StartRefusal } from './StartFamilyTreeForm';
import { useFamilyTreeStart } from './useFamilyTreeStart';

export interface StartFamilyTreeDialogProps {
  startRefusal: Refusal | null;
  onClose: () => void;
}

export function StartFamilyTreeDialog({ startRefusal, onClose }: StartFamilyTreeDialogProps): ReactElement {
  const t = useT();
  return (
    <Dialog isOpen title={t('familyTrees.newFamilyTree')} onClose={onClose}>
      {startRefusal === null ? <StartFamilyTreeDialogForm onClose={onClose} /> : <StartRefusal refusal={startRefusal} />}
    </Dialog>
  );
}

function StartFamilyTreeDialogForm({ onClose }: { onClose: () => void }): ReactElement {
  const t = useT();
  const familyTreeStart = useFamilyTreeStart();
  const actions = <DialogFormActions submitLabel={t('familyTrees.start')} pendingLabel={t('familyTrees.starting')} isPending={familyTreeStart.isPending} onCancel={onClose} />;
  return <StartFamilyTreeForm start={familyTreeStart} actions={actions} />;
}
