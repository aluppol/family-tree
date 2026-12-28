import { type ReactElement, useState } from 'react';
import { useNavigate } from 'react-router';
import type { Person, PersonProfile } from '../../api/types';
import { LoadingState } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import { profilePath } from '../../routePaths';
import { useTreeId } from '../family-tree/useTreeId';
import { fullName } from '../people/personName';
import { usePersonIdParam } from '../people/usePersonIdParam';
import { usePerson, useUpdatePerson } from '../person/personQueries';
import { NotFoundView } from '../shell/NotFoundPage';
import { PageError } from '../shell/PageStates';
import { useDocumentTitle } from '../shell/useDocumentTitle';
import { draftFromProfile, hasPersonChangedMeanwhile } from './personDraft';
import { PersonFormView } from './PersonFormView';
import { usePersonForm } from './usePersonForm';

export function EditPersonPage(): ReactElement {
  const treeId = useTreeId();
  const personId = usePersonIdParam();
  return personId === null ? <NotFoundView treeId={treeId} /> : <PersonEditor treeId={treeId} personId={personId} />;
}

function PersonEditor({ treeId, personId }: { treeId: number; personId: number }): ReactElement {
  const t = useT();
  const person = usePerson(treeId, personId);
  const [reloadCount, setReloadCount] = useState(0);
  useDocumentTitle(person.data === undefined ? t('personForm.editTitle') : t('personForm.editHeading', { name: fullName(t, person.data) }));
  function handleReload(): void {
    void person.refetch().then(() => {
      setReloadCount((count) => count + 1);
    });
  }
  if (person.isPending) {
    return <LoadingState label={t('personForm.loading')} />;
  }
  if (person.isError) {
    return <PageError error={person.error} onRetry={person.refetch} />;
  }
  return <EditPersonForm key={reloadCount} treeId={treeId} person={person.data} onReload={handleReload} />;
}

interface EditPersonFormProps {
  treeId: number;
  person: Person;
  onReload: () => void;
}

function EditPersonForm({ treeId, person, onReload }: EditPersonFormProps): ReactElement {
  const t = useT();
  const navigate = useNavigate();
  const updatePerson = useUpdatePerson(treeId);
  const [editedVersion] = useState(person.updated_at);
  function handleValidSubmit(profile: PersonProfile): void {
    updatePerson.mutate(
      { personId: person.id, profile, editedVersion },
      {
        onSuccess: () => {
          void navigate(profilePath(treeId, person.id));
        },
      },
    );
  }
  const form = usePersonForm({ initialDraft: draftFromProfile(person), serverError: updatePerson.error, onValidSubmit: handleValidSubmit });
  return (
    <PersonFormView
      heading={t('personForm.editHeading', { name: fullName(t, person) })}
      submitLabel={t('personForm.saveChanges')}
      cancelPath={profilePath(treeId, person.id)}
      isSubmitting={updatePerson.isPending}
      serverError={updatePerson.error}
      onReload={hasPersonChangedMeanwhile(updatePerson.error) ? onReload : null}
      {...form}
    />
  );
}
