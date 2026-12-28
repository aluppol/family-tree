import { type LoaderFunctionArgs, replace } from 'react-router';
import { JOIN_PATH } from '../routePaths';

export const JOIN_TOKEN_KEY = 'family-tree.join-token';

export function adoptJoinTokenFromAddress({ params }: LoaderFunctionArgs): Response {
  if (params.token !== undefined) {
    rememberJoinToken(params.token);
  }
  return replace(JOIN_PATH);
}

export function findJoinToken(): string | null {
  try {
    return window.sessionStorage.getItem(JOIN_TOKEN_KEY);
  } catch {
    return null;
  }
}

export function clearJoinToken(): void {
  window.sessionStorage.removeItem(JOIN_TOKEN_KEY);
}

function rememberJoinToken(token: string): void {
  try {
    window.sessionStorage.setItem(JOIN_TOKEN_KEY, token);
  } catch {
    return;
  }
}
