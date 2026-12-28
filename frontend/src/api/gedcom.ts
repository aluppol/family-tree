import { buildUrl, sendForm, treeApiPath } from './client';
import type { ExportFormat, ImportReport, ImportResult } from './types';

export function previewGedcomImport(treeId: number, file: File): Promise<ImportReport> {
  return sendForm<ImportReport>(treeApiPath(treeId, 'gedcom/preview/'), gedcomForm(file));
}

export function importGedcom(treeId: number, file: File): Promise<ImportResult> {
  return sendForm<ImportResult>(treeApiPath(treeId, 'gedcom/import/'), gedcomForm(file));
}

export function gedcomExportUrl(treeId: number, format: ExportFormat): string {
  return buildUrl(treeApiPath(treeId, 'gedcom/export/'), { format });
}

function gedcomForm(file: File): FormData {
  const form = new FormData();
  form.append('file', file);
  return form;
}
