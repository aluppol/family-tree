export const HOME_PATH = '/';
export const FAMILY_TREES_PATH = '/trees';
export const JOIN_PATH = '/join';
export const SIGN_OUT_PATH = '/oauth2/sign_out';

const ROUTE_ID_DIGITS = /^[1-9][0-9]*$/u;

export function treeHomePath(treeId: number): string {
  return `${FAMILY_TREES_PATH}/${String(treeId)}`;
}

export function towerPath(treeId: number, personId: number): string {
  return `${treeHomePath(treeId)}/tower/${String(personId)}`;
}

export function cardsPath(treeId: number, personId: number): string {
  return `${treeHomePath(treeId)}/cards/${String(personId)}`;
}

export function peoplePath(treeId: number): string {
  return `${treeHomePath(treeId)}/people`;
}

export function newPersonPath(treeId: number): string {
  return `${peoplePath(treeId)}/new`;
}

export function profilePath(treeId: number, personId: number): string {
  return `${peoplePath(treeId)}/${String(personId)}`;
}

export function editProfilePath(treeId: number, personId: number): string {
  return `${profilePath(treeId, personId)}/edit`;
}

export function transferPath(treeId: number): string {
  return `${treeHomePath(treeId)}/transfer`;
}

export function treeSettingsPath(treeId: number): string {
  return `${treeHomePath(treeId)}/settings`;
}

export function joinPath(token: string): string {
  return `${JOIN_PATH}/${token}`;
}

export function signOutPath(returnPath: string): string {
  return `${SIGN_OUT_PATH}?rd=${returnPath}`;
}

export function parseRouteId(segment: string | undefined): number | null {
  const parsedId = Number(segment);
  return segment !== undefined && ROUTE_ID_DIGITS.test(segment) && Number.isSafeInteger(parsedId) ? parsedId : null;
}
