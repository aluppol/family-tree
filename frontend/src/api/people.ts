import { deleteResource, getJson, sendJson, treeApiPath } from './client';
import type { PeoplePage, Person, PersonChangeInput, PersonProfile } from './types';

export interface PeoplePageRequest {
  search: string;
  offset: number;
  limit: number;
}

export interface PersonUpdate {
  personId: number;
  profile: PersonProfile;
  editedVersion: string;
}

export function fetchPeoplePage(treeId: number, { search, offset, limit }: PeoplePageRequest): Promise<PeoplePage> {
  return getJson<PeoplePage>(treeApiPath(treeId, 'people/'), { search, offset, limit });
}

export function fetchPerson(treeId: number, personId: number): Promise<Person> {
  return getJson<Person>(personPath(treeId, personId));
}

export function createPerson(treeId: number, profile: PersonProfile): Promise<Person> {
  return sendJson<Person>('POST', treeApiPath(treeId, 'people/'), profile);
}

export function updatePerson(treeId: number, { personId, profile, editedVersion }: PersonUpdate): Promise<Person> {
  const change: PersonChangeInput = { ...profile, updated_at: editedVersion };
  return sendJson<Person>('PUT', personPath(treeId, personId), change);
}

export function deletePerson(treeId: number, personId: number): Promise<void> {
  return deleteResource(personPath(treeId, personId));
}

function personPath(treeId: number, personId: number): string {
  return treeApiPath(treeId, `people/${String(personId)}/`);
}
