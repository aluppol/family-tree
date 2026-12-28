import { buildUrl, deleteResource, putBinary, treeApiPath } from './client';

const photoRevisions = new Map<number, number>();
const revisionListeners = new Set<() => void>();

export function photoUrl(treeId: number, personId: number): string {
  return buildUrl(photoPath(treeId, personId), { revision: photoRevisions.get(personId) });
}

export function subscribeToPhotoRevisions(listener: () => void): () => void {
  revisionListeners.add(listener);
  return () => {
    revisionListeners.delete(listener);
  };
}

export function markPhotoRevised(personId: number): void {
  photoRevisions.set(personId, (photoRevisions.get(personId) ?? 0) + 1);
  for (const listener of revisionListeners) {
    listener();
  }
}

export async function uploadPhoto(treeId: number, { personId, photo }: { personId: number; photo: Blob }): Promise<void> {
  await putBinary(photoPath(treeId, personId), photo);
}

export async function removePhoto(treeId: number, personId: number): Promise<void> {
  await deleteResource(photoPath(treeId, personId));
}

function photoPath(treeId: number, personId: number): string {
  return treeApiPath(treeId, `people/${String(personId)}/photo/`);
}
