import type { Refusal } from '../api/types';
import { isTextKey, type Translate } from '../i18n/translate';

export function refusalText(refusal: Refusal, t: Translate): string {
  const key = `errors.${refusal.code}`;
  return isTextKey(key) ? t(key, { message: refusal.message }) : refusal.message;
}
