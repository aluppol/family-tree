import type { ReactElement } from 'react';
import { useNavigate } from 'react-router';
import type { PersonProfile } from '../../api/types';
import { useT } from '../../i18n/languageContext';
import { peoplePath, profilePath } from '../../routePaths';
import { useTreeId } from '../family-tree/useTreeId';
import { useCreatePerson } from '../person/personQueries';
import { useDocumentTitle } from '../shell/useDocumentTitle';
import { EMPTY_PERSON_DRAFT } from './personDraft';
import { PersonFormView } from './PersonFormView';
import { usePersonForm } from './usePersonForm';

export function NewPersonPage(): ReactElement {
  const t = useT();
  useDocumentTitle(t('personForm.newHeading'));
  const navigate = useNavigate();
  const treeId = useTreeId();
  const createPerson = useCreatePerson(treeId);
  function handleValidSubmit(profile: PersonProfile): void {
    createPerson.mutate(profile, {
      onSuccess: (person) => {
        void navigate(profilePath(treeId, person.id));
      },
    });
  }
  const form = usePersonForm({ initialDraft: EMPTY_PERSON_DRAFT, serverError: createPerson.error, onValidSubmit: handleValidSubmit });
  return (
    <PersonFormView
      heading={t('personForm.newHeading')}
      submitLabel={t('personForm.addSubmit')}
      cancelPath={peoplePath(treeId)}
      isSubmitting={createPerson.isPending}
      serverError={createPerson.error}
      onReload={null}
      {...form}
    />
  );
}
