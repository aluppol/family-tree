import { getJson, sendJson } from './client';
import type { FamilyTreeOverview, TreeGraph, Viewer } from './types';

export function fetchViewer(): Promise<Viewer> {
  return getJson<Viewer>('/api/me/');
}

export function fetchFamilyTreeOverview(): Promise<FamilyTreeOverview> {
  return getJson<FamilyTreeOverview>('/api/workspace/');
}

export function fetchTreeGraph(): Promise<TreeGraph> {
  return getJson<TreeGraph>('/api/workspace/graph/');
}

export function setHomePerson(personId: number): Promise<FamilyTreeOverview> {
  return sendJson<FamilyTreeOverview>('PUT', '/api/workspace/home-person/', { person_id: personId });
}
