import type { NewTreeInvitation } from '../api/types';
import { joinPath } from '../routePaths';

export function invitationLinkOf(newTreeInvitation: NewTreeInvitation): string {
  return new URL(joinPath(newTreeInvitation.token), window.location.origin).href;
}
