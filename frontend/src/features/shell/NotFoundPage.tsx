import type { ReactElement } from 'react';
import { ButtonLink, EmptyState, PageContainer } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import { HOME_PATH, peoplePath } from '../../routePaths';
import { useDocumentTitle } from './useDocumentTitle';

export function NotFoundPage(): ReactElement {
  const t = useT();
  useDocumentTitle(t('shell.notFoundTitle'));
  return <NotFoundView treeId={null} />;
}

export function NotFoundView({ treeId }: { treeId: number | null }): ReactElement {
  const t = useT();
  return (
    <PageContainer width="narrow">
      <EmptyState titleLevel={1} icon="search" title={t('shell.notFoundTitle')} actions={<NotFoundActions treeId={treeId} />}>
        <p>{t('shell.notFoundMessage')}</p>
      </EmptyState>
    </PageContainer>
  );
}

function NotFoundActions({ treeId }: { treeId: number | null }): ReactElement {
  const t = useT();
  return (
    <>
      <ButtonLink to={HOME_PATH} variant="primary">
        {t('states.goToTree')}
      </ButtonLink>
      {treeId !== null && <ButtonLink to={peoplePath(treeId)}>{t('shell.browsePeople')}</ButtonLink>}
    </>
  );
}
