import { type UseMutationResult, useMutation, useQueryClient } from '@tanstack/react-query';
import { importGedcom, previewGedcomImport } from '../../api/gedcom';
import type { ImportReport, ImportResult } from '../../api/types';

export function usePreviewImport(treeId: number): UseMutationResult<ImportReport, Error, File> {
  return useMutation({ mutationFn: (file) => previewGedcomImport(treeId, file) });
}

export function useImportGedcom(treeId: number): UseMutationResult<ImportResult, Error, File> {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (file) => importGedcom(treeId, file),
    onSuccess: () => queryClient.invalidateQueries(),
  });
}
