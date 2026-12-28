import { type UseMutationResult, type UseQueryResult, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { type PersonUpdate, createPerson, deletePerson, fetchPerson, updatePerson } from '../../api/people';
import type { Person, PersonProfile } from '../../api/types';
import { markPersonGone, personKey, refreshFamilyViews, refreshPeople } from '../../lib/queryKeys';
import { relativeIds } from './relativeIds';

export function usePerson(treeId: number, personId: number): UseQueryResult<Person> {
  return useQuery({ queryKey: personKey(treeId, personId), queryFn: () => fetchPerson(treeId, personId) });
}

export function useCreatePerson(treeId: number): UseMutationResult<Person, Error, PersonProfile> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (profile) => createPerson(treeId, profile),
    onSuccess: async (person) => {
      queryClient.setQueryData(personKey(treeId, person.id), person);
      await refreshFamilyViews(queryClient, treeId);
    },
  });
}

export function useUpdatePerson(treeId: number): UseMutationResult<Person, Error, PersonUpdate> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (update) => updatePerson(treeId, update),
    onSuccess: async (person) => {
      queryClient.setQueryData(personKey(treeId, person.id), person);
      await Promise.all([refreshPeople(queryClient, treeId, relativeIds(person)), refreshFamilyViews(queryClient, treeId)]);
    },
  });
}

export function useDeletePerson(treeId: number): UseMutationResult<void, Error, Person> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (person) => deletePerson(treeId, person.id),
    onSuccess: async (_nothing, person) => {
      markPersonGone(queryClient, treeId, person.id);
      await Promise.all([refreshPeople(queryClient, treeId, relativeIds(person)), refreshFamilyViews(queryClient, treeId)]);
    },
  });
}
