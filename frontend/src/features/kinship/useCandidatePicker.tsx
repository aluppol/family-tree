import { useState } from 'react';
import type { PersonSummary } from '../../api/types';
import { Avatar, type ComboboxOption, Icon } from '../../design/components';
import { useDebouncedValue } from '../../hooks/useDebouncedValue';
import { useT } from '../../i18n/languageContext';
import type { Translate } from '../../i18n/translate';
import { formatLifeYears } from '../dates/format';
import { fullName } from '../people/personName';
import styles from './Kinship.module.scss';
import { type CandidateSource, useCandidates } from './kinshipQueries';

const SEARCH_DELAY_IN_MILLISECONDS = 250;

const NEW_PERSON_OPTION_ID = 'new-person';

export interface PersonOption extends ComboboxOption {
  kind: 'person';
  person: PersonSummary;
}

export interface NewPersonOption extends ComboboxOption {
  kind: 'new-person';
  typedName: string;
}

export type CandidateOption = PersonOption | NewPersonOption;

export interface CandidatePicker {
  query: string;
  onQueryChange: (query: string) => void;
  options: CandidateOption[];
  onSelect: (option: CandidateOption) => void;
  isLoading: boolean;
  selectedPerson: PersonSummary | null;
}

export function useCandidatePicker(source: CandidateSource, personId: number, onChooseNewPerson: (typedName: string) => void): CandidatePicker {
  const t = useT();
  const [query, setQuery] = useState('');
  const [selectedPerson, setSelectedPerson] = useState<PersonSummary | null>(null);
  const typedText = query.trim();
  const search = useDebouncedValue(typedText, SEARCH_DELAY_IN_MILLISECONDS);
  const candidates = useCandidates(source, { personId, search });
  const isAnswerForTypedText = search === typedText && !candidates.isPending;
  function handleQueryChange(nextQuery: string): void {
    setQuery(nextQuery);
    setSelectedPerson(null);
  }
  function handleSelect(option: CandidateOption): void {
    if (option.kind === 'new-person') {
      onChooseNewPerson(option.typedName);
    } else {
      setSelectedPerson(option.person);
      setQuery(option.label);
    }
  }
  return {
    query,
    onQueryChange: handleQueryChange,
    options: isAnswerForTypedText ? answerOptions(t, candidates.data ?? [], selectedPerson === null ? typedText : '') : [],
    onSelect: handleSelect,
    isLoading: !isAnswerForTypedText,
    selectedPerson,
  };
}

function answerOptions(t: Translate, people: readonly PersonSummary[], typedName: string): CandidateOption[] {
  return [...people.map((person) => personOption(t, person)), ...newPersonOptions(t, typedName)];
}

function personOption(t: Translate, person: PersonSummary): PersonOption {
  const lifeYears = formatLifeYears(t, person);
  return {
    kind: 'person',
    id: person.id,
    label: fullName(t, person),
    description: lifeYears === '' ? undefined : lifeYears,
    leading: <Avatar person={person} size="small" />,
    person,
  };
}

function newPersonOptions(t: Translate, typedName: string): NewPersonOption[] {
  if (typedName === '') {
    return [];
  }
  const leading = (
    <span className={styles.newPersonMark}>
      <Icon name="plus" />
    </span>
  );
  return [{ kind: 'new-person', id: NEW_PERSON_OPTION_ID, label: t('kinship.newPersonOption', { name: typedName }), leading, typedName }];
}
