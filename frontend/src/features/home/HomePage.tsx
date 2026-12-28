import type { ReactElement } from 'react';
import { Navigate } from 'react-router';
import { LoadingState } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import { towerPath } from '../../routePaths';
import { useFamilyTreeOverview } from '../family-tree/familyTreeQueries';
import { useFirstPerson } from '../people/peopleQueries';
import { PageError } from '../shell/PageStates';
import { useDocumentTitle } from '../shell/useDocumentTitle';
import { EmptyTreeView } from './EmptyTreeView';

export function HomePage(): ReactElement {
  const t = useT();
  const familyTreeOverview = useFamilyTreeOverview();
  useDocumentTitle(null);
  if (familyTreeOverview.isPending) {
    return <LoadingState label={t('home.opening')} />;
  }
  if (familyTreeOverview.isError) {
    return <PageError error={familyTreeOverview.error} onRetry={familyTreeOverview.refetch} />;
  }
  if (familyTreeOverview.data.home_person_id !== null) {
    return <Navigate replace to={towerPath(familyTreeOverview.data.home_person_id)} />;
  }
  return familyTreeOverview.data.people_count > 0 ? <FirstPersonRedirect /> : <EmptyTreeView />;
}

function FirstPersonRedirect(): ReactElement {
  const t = useT();
  const firstPerson = useFirstPerson();
  if (firstPerson.isPending) {
    return <LoadingState label={t('home.opening')} />;
  }
  if (firstPerson.isError) {
    return <PageError error={firstPerson.error} onRetry={firstPerson.refetch} />;
  }
  return firstPerson.data === null ? <EmptyTreeView /> : <Navigate replace to={towerPath(firstPerson.data.id)} />;
}
