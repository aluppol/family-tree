import type { ChangeEvent, ReactElement, ReactNode, SubmitEvent } from 'react';
import type { Refusal } from '../../api/types';
import { InlineError, TextField } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import { refusalText } from '../../lib/refusals';
import styles from './FamilyTrees.module.scss';
import type { FamilyTreeStart } from './useFamilyTreeStart';

export interface StartFamilyTreeFormProps {
  start: FamilyTreeStart;
  actions: ReactNode;
}

export function StartFamilyTreeForm({ start, actions }: StartFamilyTreeFormProps): ReactElement {
  const t = useT();
  function handleNameChange(event: ChangeEvent<HTMLInputElement>): void {
    start.onNameChange(event.target.value);
  }
  function handleSubmit(event: SubmitEvent<HTMLFormElement>): void {
    event.preventDefault();
    start.onSubmit();
  }
  return (
    <form className={styles.startForm} noValidate onSubmit={handleSubmit}>
      <TextField label={t('familyTrees.nameLabel')} value={start.name} onChange={handleNameChange} error={start.nameError} autoComplete="off" />
      <InlineError error={start.requestError} />
      {actions}
    </form>
  );
}

export function StartRefusal({ refusal }: { refusal: Refusal }): ReactElement {
  const t = useT();
  return <p className={styles.startRefusal}>{refusalText(refusal, t)}</p>;
}
