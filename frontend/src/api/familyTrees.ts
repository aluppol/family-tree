import { deleteResource, getJson, sendJson, treeApiPath } from './client';
import type { FamilyTreeChoice, FamilyTreeNameInput, FamilyTreeOverview, PageQueryInput, TreeGraph } from './types';

export function fetchFamilyTreeChoice({ offset, limit }: PageQueryInput): Promise<FamilyTreeChoice> {
  return getJson<FamilyTreeChoice>('/api/trees/', { offset, limit });
}

export function startFamilyTree(familyTreeNameInput: FamilyTreeNameInput): Promise<FamilyTreeOverview> {
  return sendJson<FamilyTreeOverview>('POST', '/api/trees/', familyTreeNameInput);
}

export function fetchFamilyTreeOverview(treeId: number): Promise<FamilyTreeOverview> {
  return getJson<FamilyTreeOverview>(treeApiPath(treeId, ''));
}

export function renameFamilyTree(treeId: number, familyTreeNameInput: FamilyTreeNameInput): Promise<FamilyTreeOverview> {
  return sendJson<FamilyTreeOverview>('PUT', treeApiPath(treeId, ''), familyTreeNameInput);
}

export function deleteFamilyTree(treeId: number): Promise<void> {
  return deleteResource(treeApiPath(treeId, ''));
}

export function fetchTreeGraph(treeId: number): Promise<TreeGraph> {
  return getJson<TreeGraph>(treeApiPath(treeId, 'graph/'));
}

export function setHomePerson(treeId: number, personId: number): Promise<FamilyTreeOverview> {
  return sendJson<FamilyTreeOverview>('PUT', treeApiPath(treeId, 'home-person/'), { person_id: personId });
}
