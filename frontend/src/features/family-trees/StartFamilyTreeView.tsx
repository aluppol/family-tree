import type { ReactElement } from 'react';
import { Button, PageContainer, PageHeader } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import styles from './FamilyTrees.module.scss';
import { StartFamilyTreeForm } from './StartFamilyTreeForm';
import type { FamilyTreeStart } from './useFamilyTreeStart';

export interface StartFamilyTreeViewProps {
  start: FamilyTreeStart;
}

export function StartFamilyTreeView({ start }: StartFamilyTreeViewProps): ReactElement {
  const t = useT();
  return (
    <PageContainer width="narrow">
      <PageHeader title={t('familyTrees.startTitle')} />
      <StartFamilyTreeForm start={start} actions={<StartButton isPending={start.isPending} />} />
      <p className={styles.inviteHint}>{t('familyTrees.inviteHint')}</p>
    </PageContainer>
  );
}

function StartButton({ isPending }: { isPending: boolean }): ReactElement {
  const t = useT();
  return (
    <div className={styles.startActions}>
      <Button type="submit" variant="primary" aria-disabled={isPending}>
        {isPending ? t('familyTrees.starting') : t('familyTrees.start')}
      </Button>
    </div>
  );
}
