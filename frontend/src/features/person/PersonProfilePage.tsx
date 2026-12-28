import type { ReactElement } from 'react';
import type { Person } from '../../api/types';
import { LoadingState, PageContainer } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import { useTreeId } from '../family-tree/useTreeId';
import { CHILDREN, PARENTS } from '../kinship/relations';
import { ParentLinksPanel } from '../kinship/ParentLinksPanel';
import { PartnershipsPanel } from '../kinship/PartnershipsPanel';
import { fullName } from '../people/personName';
import { usePersonIdParam } from '../people/usePersonIdParam';
import { PhotoPanel } from '../photos/PhotoPanel';
import { NotFoundView } from '../shell/NotFoundPage';
import { PageError } from '../shell/PageStates';
import { useDocumentTitle } from '../shell/useDocumentTitle';
import { usePerson } from './personQueries';
import styles from './Profile.module.scss';
import { BiographyView, LifeFactsView } from './ProfileFactsView';
import { ProfileHeader } from './ProfileHeader';

export function PersonProfilePage(): ReactElement {
  const treeId = useTreeId();
  const personId = usePersonIdParam();
  return personId === null ? <NotFoundView treeId={treeId} /> : <PersonProfile treeId={treeId} personId={personId} />;
}

function PersonProfile({ treeId, personId }: { treeId: number; personId: number }): ReactElement {
  const t = useT();
  const person = usePerson(treeId, personId);
  useDocumentTitle(person.data === undefined ? null : fullName(t, person.data));
  if (person.isPending) {
    return <LoadingState label={t('personForm.loading')} />;
  }
  if (person.isError) {
    return <PageError error={person.error} onRetry={person.refetch} />;
  }
  return <ProfileContent treeId={treeId} person={person.data} />;
}

function ProfileContent({ treeId, person }: { treeId: number; person: Person }): ReactElement {
  return (
    <PageContainer>
      <ProfileHeader treeId={treeId} person={person} />
      <div className={styles.layout}>
        <div className={styles.aside}>
          <PhotoPanel treeId={treeId} person={person} />
          <LifeFactsView person={person} />
        </div>
        <div className={styles.details}>
          <BiographyView biography={person.biography} />
          <ParentLinksPanel treeId={treeId} person={person} relation={PARENTS} />
          <PartnershipsPanel treeId={treeId} person={person} />
          <ParentLinksPanel treeId={treeId} person={person} relation={CHILDREN} />
        </div>
      </div>
    </PageContainer>
  );
}
