import { type QueryClient, type UseMutationResult, useMutation, useQueryClient } from '@tanstack/react-query';
import { markPhotoRevised, removePhoto, uploadPhoto } from '../../api/photos';
import type { Person } from '../../api/types';
import { refreshFamilyViews, refreshPeople } from '../../lib/queryKeys';
import { relativeIds } from '../person/relativeIds';

export interface PhotoUpload {
  person: Person;
  photo: Blob;
}

export function useUploadPhoto(treeId: number): UseMutationResult<void, Error, PhotoUpload> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ person, photo }) => uploadPhoto(treeId, { personId: person.id, photo }),
    onSuccess: (_nothing, { person }) => {
      markPhotoRevised(person.id);
      return refreshPhotoViews(queryClient, treeId, person);
    },
  });
}

export function useRemovePhoto(treeId: number): UseMutationResult<void, Error, Person> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (person) => removePhoto(treeId, person.id),
    onSuccess: (_nothing, person) => refreshPhotoViews(queryClient, treeId, person),
  });
}

async function refreshPhotoViews(queryClient: QueryClient, treeId: number, person: Person): Promise<void> {
  await Promise.all([refreshPeople(queryClient, treeId, [person.id, ...relativeIds(person)]), refreshFamilyViews(queryClient, treeId)]);
}
