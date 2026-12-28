import type { ReactElement } from 'react';
import { Navigate } from 'react-router';
import { LoadingState } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import { startingPathOf } from '../../lib/startingPath';
import { useFamilyTreeChoice } from '../family-tree/familyTreeQueries';
import { StartFamilyTreeView } from '../family-trees/StartFamilyTreeView';
import { useFamilyTreeStart } from '../family-trees/useFamilyTreeStart';
import { PageError } from '../shell/PageStates';
import { useDocumentTitle } from '../shell/useDocumentTitle';

export function HomePage(): ReactElement {
  const t = useT();
  const familyTreeChoice = useFamilyTreeChoice();
  const familyTreeStart = useFamilyTreeStart();
  useDocumentTitle(null);
  if (familyTreeChoice.isPending) {
    return <LoadingState label={t('home.opening')} />;
  }
  if (familyTreeChoice.isError) {
    return <PageError error={familyTreeChoice.error} onRetry={familyTreeChoice.refetch} />;
  }
  const startingPath = startingPathOf(familyTreeChoice.data);
  return startingPath === null ? <StartFamilyTreeView start={familyTreeStart} /> : <Navigate replace to={startingPath} />;
}
