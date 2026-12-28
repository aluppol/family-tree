import type { ReactElement } from 'react';
import { Navigate } from 'react-router';
import { LoadingState } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import { towerPath } from '../../routePaths';
import { useFamilyTreeOverview } from '../family-tree/familyTreeQueries';
import { useTreeId } from '../family-tree/useTreeId';
import { useFirstPerson } from '../people/peopleQueries';
import { PageError } from '../shell/PageStates';
import { useDocumentTitle } from '../shell/useDocumentTitle';
import { EmptyTreeView } from './EmptyTreeView';

export function TreeHomePage(): ReactElement {
  const t = useT();
  const treeId = useTreeId();
  const familyTreeOverview = useFamilyTreeOverview(treeId);
  useDocumentTitle(null);
  if (familyTreeOverview.isPending) {
    return <LoadingState label={t('home.opening')} />;
  }
  if (familyTreeOverview.isError) {
    return <PageError error={familyTreeOverview.error} onRetry={familyTreeOverview.refetch} />;
  }
  if (familyTreeOverview.data.home_person_id !== null) {
    return <Navigate replace to={towerPath(treeId, familyTreeOverview.data.home_person_id)} />;
  }
  return familyTreeOverview.data.people_count > 0 ? <FirstPersonRedirect treeId={treeId} /> : <EmptyTreeView treeId={treeId} />;
}

function FirstPersonRedirect({ treeId }: { treeId: number }): ReactElement {
  const t = useT();
  const firstPerson = useFirstPerson(treeId);
  if (firstPerson.isPending) {
    return <LoadingState label={t('home.opening')} />;
  }
  if (firstPerson.isError) {
    return <PageError error={firstPerson.error} onRetry={firstPerson.refetch} />;
  }
  return firstPerson.data === null ? <EmptyTreeView treeId={treeId} /> : <Navigate replace to={towerPath(treeId, firstPerson.data.id)} />;
}
