import type { UseMutationResult } from '@tanstack/react-query';
import { findFieldErrorMessage } from '../../api/errorKind';
import type { FamilyTreeNameInput, FamilyTreeOverview } from '../../api/types';
import type { Translate } from '../../i18n/translate';

export interface FamilyTreeNameFeedback {
  nameError: string | undefined;
  requestError: Error | null;
}

export function familyTreeNameFeedbackOf(nameRequest: UseMutationResult<FamilyTreeOverview, Error, FamilyTreeNameInput>, name: string, t: Translate): FamilyTreeNameFeedback {
  const nameRefusalText = findFieldErrorMessage(nameRequest.error, 'name', t);
  const isSentNameUnchanged = nameRequest.variables?.name === name.trim();
  return {
    nameError: isSentNameUnchanged ? nameRefusalText : undefined,
    requestError: nameRefusalText === undefined ? nameRequest.error : null,
  };
}
