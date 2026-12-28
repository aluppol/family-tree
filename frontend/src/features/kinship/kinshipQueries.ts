import { type QueryClient, type UseMutationResult, type UseQueryResult, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  type CandidateSearch,
  type NewRelativeRequest,
  type ParentLinkKindChange,
  type PartnershipTermsChange,
  changeParentLinkKind,
  changePartnershipTerms,
  createParentLink,
  createPartnership,
  removeParentLink,
  removePartnership,
} from '../../api/kinship';
import type { ParentLink, ParentLinkInput, Partnership, PartnershipInput, Person, PersonSummary } from '../../api/types';
import { type CandidateList, candidatesKey, refreshFamilyViews, refreshPeople } from '../../lib/queryKeys';

export interface ParentLinkRemoval {
  linkId: number;
  personIds: readonly number[];
}

export interface PartnershipRemoval {
  partnershipId: number;
  personIds: readonly number[];
}

export interface CandidateSource {
  list: CandidateList;
  fetchCandidates: (treeId: number, search: CandidateSearch) => Promise<PersonSummary[]>;
}

export function useCandidates(treeId: number, source: CandidateSource, search: CandidateSearch): UseQueryResult<PersonSummary[]> {
  return useQuery({
    queryKey: candidatesKey(treeId, { list: source.list, ...search }),
    queryFn: () => source.fetchCandidates(treeId, search),
  });
}

export function useCreateParentLink(treeId: number): UseMutationResult<ParentLink, Error, ParentLinkInput> {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn: (input) => createParentLink(treeId, input), onSuccess: (link) => refreshKinship(queryClient, treeId, [link.parent_id, link.child_id]) });
}

export function useChangeParentLinkKind(treeId: number): UseMutationResult<ParentLink, Error, ParentLinkKindChange> {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn: (change) => changeParentLinkKind(treeId, change), onSuccess: (link) => refreshKinship(queryClient, treeId, [link.parent_id, link.child_id]) });
}

export function useRemoveParentLink(treeId: number): UseMutationResult<void, Error, ParentLinkRemoval> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ linkId }) => removeParentLink(treeId, linkId),
    onSuccess: (_nothing, { personIds }) => refreshKinship(queryClient, treeId, personIds),
  });
}

export function useCreatePartnership(treeId: number): UseMutationResult<Partnership, Error, PartnershipInput> {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn: (input) => createPartnership(treeId, input), onSuccess: (partnership) => refreshKinship(queryClient, treeId, partnerIds(partnership)) });
}

export function useChangePartnershipTerms(treeId: number): UseMutationResult<Partnership, Error, PartnershipTermsChange> {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn: (change) => changePartnershipTerms(treeId, change), onSuccess: (partnership) => refreshKinship(queryClient, treeId, partnerIds(partnership)) });
}

export function useRemovePartnership(treeId: number): UseMutationResult<void, Error, PartnershipRemoval> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ partnershipId }) => removePartnership(treeId, partnershipId),
    onSuccess: (_nothing, { personIds }) => refreshKinship(queryClient, treeId, personIds),
  });
}

export function useCreateNewRelative<Request extends NewRelativeRequest>(treeId: number, createNewRelative: (treeId: number, request: Request) => Promise<Person>): UseMutationResult<Person, Error, Request> {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn: (request) => createNewRelative(treeId, request), onSuccess: (relative, { personId }) => refreshKinship(queryClient, treeId, [personId, relative.id]) });
}

async function refreshKinship(queryClient: QueryClient, treeId: number, personIds: readonly number[]): Promise<void> {
  await Promise.all([refreshPeople(queryClient, treeId, personIds), refreshFamilyViews(queryClient, treeId)]);
}

function partnerIds(partnership: Partnership): number[] {
  return [partnership.first_partner_id, partnership.second_partner_id];
}
