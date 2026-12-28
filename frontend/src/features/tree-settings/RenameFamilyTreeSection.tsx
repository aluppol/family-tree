import type { ChangeEvent, ReactElement, SubmitEvent } from 'react';
import { Button, CardSection, InlineError, TextField } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import styles from './TreeSettings.module.scss';
import type { FamilyTreeRename } from './useFamilyTreeRename';

export interface RenameFamilyTreeSectionProps {
  rename: FamilyTreeRename;
}

export function RenameFamilyTreeSection({ rename }: RenameFamilyTreeSectionProps): ReactElement {
  const t = useT();
  function handleNameChange(event: ChangeEvent<HTMLInputElement>): void {
    rename.onNameChange(event.target.value);
  }
  function handleSubmit(event: SubmitEvent<HTMLFormElement>): void {
    event.preventDefault();
    rename.onSubmit();
  }
  return (
    <CardSection title={t('treeSettings.nameSection')}>
      <form className={styles.renameForm} noValidate onSubmit={handleSubmit}>
        <TextField label={t('familyTrees.nameLabel')} value={rename.name} onChange={handleNameChange} error={rename.nameError} autoComplete="off" />
        <InlineError error={rename.requestError} />
        <div className={styles.formActions}>
          <Button type="submit" variant="primary" aria-disabled={rename.isPending}>
            {rename.isPending ? t('common.saving') : t('common.save')}
          </Button>
        </div>
      </form>
    </CardSection>
  );
}
