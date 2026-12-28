import type { ReactElement } from 'react';
import { useNavigate } from 'react-router';
import { gedcomExportUrl } from '../../api/gedcom';
import type { FamilyTreeOverview } from '../../api/types';
import { ConfirmDialog, Icon } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import { FAMILY_TREES_PATH } from '../../routePaths';
import { useDeleteFamilyTree } from '../family-tree/familyTreeQueries';
import styles from './TreeSettings.module.scss';

export interface DeleteFamilyTreeDialogProps {
  familyTreeOverview: FamilyTreeOverview;
  onClose: () => void;
}

export function DeleteFamilyTreeDialog({ familyTreeOverview, onClose }: DeleteFamilyTreeDialogProps): ReactElement {
  const t = useT();
  const navigate = useNavigate();
  const deleteFamilyTree = useDeleteFamilyTree(familyTreeOverview.id);
  function handleConfirm(): void {
    deleteFamilyTree.mutate(undefined, { onSuccess: () => void navigate(FAMILY_TREES_PATH, { replace: true }) });
  }
  return (
    <ConfirmDialog isOpen title={t('treeSettings.deleteTitle', { tree: familyTreeOverview.name })} confirmLabel={t('treeSettings.deleteConfirm')} onConfirm={handleConfirm} onCancel={onClose} isPending={deleteFamilyTree.isPending} error={deleteFamilyTree.error}>
      <p>{t('treeSettings.deleteMessage', { tree: familyTreeOverview.name, count: familyTreeOverview.people_count })}</p>
      <p>
        <a className={styles.downloadLink} href={gedcomExportUrl(familyTreeOverview.id, 'gedzip')} download>
          <Icon name="download" />
          {t('treeSettings.downloadFirst')}
        </a>
      </p>
      <p className={styles.hint}>{t('treeSettings.downloadRetry')}</p>
    </ConfirmDialog>
  );
}
