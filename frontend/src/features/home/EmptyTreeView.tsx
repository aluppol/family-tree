import type { ReactElement } from 'react';
import { ButtonLink, EmptyState, Icon, PageContainer } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import { newPersonPath, transferPath } from '../../routePaths';

export function EmptyTreeView({ treeId }: { treeId: number }): ReactElement {
  const t = useT();
  return (
    <PageContainer width="narrow">
      <EmptyState titleLevel={1} title={t('home.emptyTitle')} actions={<EmptyTreeActions treeId={treeId} />}>
        <p>{t('home.emptyMessage')}</p>
      </EmptyState>
    </PageContainer>
  );
}

function EmptyTreeActions({ treeId }: { treeId: number }): ReactElement {
  const t = useT();
  return (
    <>
      <ButtonLink to={newPersonPath(treeId)} variant="primary">
        <Icon name="plus" />
        {t('home.addFirstPerson')}
      </ButtonLink>
      <ButtonLink to={transferPath(treeId)}>
        <Icon name="upload" />
        {t('people.importGedcom')}
      </ButtonLink>
    </>
  );
}
