import type { ReactElement } from 'react';
import { CardSection, PageContainer, PageHeader } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import { RenameFamilyTreeSection } from './RenameFamilyTreeSection';
import styles from './TreeSettings.module.scss';
import type { FamilyTreeRename } from './useFamilyTreeRename';

export interface SandboxSettingsViewProps {
  name: FamilyTreeRename;
}

export function SandboxSettingsView({ name }: SandboxSettingsViewProps): ReactElement {
  const t = useT();
  return (
    <PageContainer>
      <PageHeader title={t('treeSettings.title')} />
      <div className={styles.sections}>
        <RenameFamilyTreeSection rename={name} />
        <CardSection title={t('treeSettings.sharingSection')}>
          <p className={styles.empty}>{t('treeSettings.sharingNeedsAccount')}</p>
        </CardSection>
      </div>
    </PageContainer>
  );
}
