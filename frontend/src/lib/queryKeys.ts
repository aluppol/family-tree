import type { QueryClient, QueryKey } from '@tanstack/react-query';
import type { PageQueryInput } from '../api/types';

export type CandidateList = 'parents' | 'children' | 'partners';

export interface CandidatesKeyParts {
  list: CandidateList;
  personId: number;
  search: string;
}

export const VIEWER_KEY: QueryKey = ['viewer'];

const FAMILY_TREE_CHOICE_KEY: QueryKey = ['family-tree-choice'];

export function familyTreeChoiceKey({ offset, limit }: PageQueryInput): QueryKey {
  return [...FAMILY_TREE_CHOICE_KEY, offset, limit];
}

export function familyTreeChoicePagesKey(): QueryKey {
  return [...FAMILY_TREE_CHOICE_KEY, 'pages'];
}

export function familyTreeKey(treeId: number | null): QueryKey {
  return [...treeKey(treeId), 'overview'];
}

export function treeMembershipPagesKey(treeId: number): QueryKey {
  return [...treeKey(treeId), 'memberships'];
}

export function treeInvitationPagesKey(treeId: number): QueryKey {
  return [...treeKey(treeId), 'invitations'];
}

export function treeInvitationPreviewKey(token: string): QueryKey {
  return ['tree-invitation-preview', token];
}

export function treeGraphKey(treeId: number): QueryKey {
  return [...chartsKey(treeId), 'whole-tree'];
}

export function chartKey(treeId: number, personId: number): QueryKey {
  return [...chartsKey(treeId), personId];
}

export function peopleSearchKey(treeId: number, search: string): QueryKey {
  return [...peopleListsKey(treeId), 'search', search];
}

export function firstPersonKey(treeId: number): QueryKey {
  return [...peopleListsKey(treeId), 'first'];
}

export function personKey(treeId: number, personId: number): QueryKey {
  return [...treeKey(treeId), 'person', personId];
}

export function candidatesKey(treeId: number, { list, personId, search }: CandidatesKeyParts): QueryKey {
  return [...candidateListsKey(treeId), list, personId, search];
}

export async function refreshPeople(queryClient: QueryClient, treeId: number, personIds: readonly number[]): Promise<void> {
  const uniqueIds = [...new Set(personIds)];
  await Promise.all(uniqueIds.map((personId) => queryClient.invalidateQueries({ queryKey: personKey(treeId, personId) })));
}

export async function refreshFamilyViews(queryClient: QueryClient, treeId: number): Promise<void> {
  const familyViewKeys = [peopleListsKey(treeId), candidateListsKey(treeId), chartsKey(treeId), familyTreeKey(treeId)];
  await Promise.all(familyViewKeys.map((queryKey) => queryClient.invalidateQueries({ queryKey })));
}

export async function refreshTreeSharing(queryClient: QueryClient, treeId: number): Promise<void> {
  await Promise.all([treeMembershipPagesKey(treeId), treeInvitationPagesKey(treeId)].map((queryKey) => queryClient.invalidateQueries({ queryKey })));
}

export async function refreshTreeInvitations(queryClient: QueryClient, treeId: number): Promise<void> {
  await queryClient.invalidateQueries({ queryKey: treeInvitationPagesKey(treeId) });
}

export function markPersonGone(queryClient: QueryClient, treeId: number, personId: number): void {
  void queryClient.invalidateQueries({ queryKey: personKey(treeId, personId), refetchType: 'none' });
}

export function markFamilyTreeGone(queryClient: QueryClient, treeId: number): void {
  void queryClient.invalidateQueries({ queryKey: treeKey(treeId), refetchType: 'none' });
}

function treeKey(treeId: number | null): QueryKey {
  return ['tree', treeId];
}

function chartsKey(treeId: number): QueryKey {
  return [...treeKey(treeId), 'chart'];
}

function peopleListsKey(treeId: number): QueryKey {
  return [...treeKey(treeId), 'people'];
}

function candidateListsKey(treeId: number): QueryKey {
  return [...treeKey(treeId), 'candidates'];
}
