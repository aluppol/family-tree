import type { UseMutationResult } from '@tanstack/react-query';
import { type ReactElement, useState } from 'react';
import type { ImportReport, ImportResult } from '../../api/types';
import { useT } from '../../i18n/languageContext';
import { useFamilyTreeOverview } from '../family-tree/familyTreeQueries';
import { useTreeId } from '../family-tree/useTreeId';
import { useDocumentTitle } from '../shell/useDocumentTitle';
import type { ImportStep } from './ImportStepView';
import { useImportGedcom, usePreviewImport } from './transferMutations';
import { TransferView } from './TransferView';

export function TransferPage(): ReactElement {
  const t = useT();
  useDocumentTitle(t('transfer.title'));
  const treeId = useTreeId();
  const [file, setFile] = useState<File | null>(null);
  const preview = usePreviewImport(treeId);
  const importFile = useImportGedcom(treeId);
  const familyTreeOverview = useFamilyTreeOverview(treeId);
  function handleFileSelect(chosenFile: File): void {
    setFile(chosenFile);
    importFile.reset();
    preview.mutate(chosenFile);
  }
  function handleImport(): void {
    if (file !== null && !importFile.isPending) {
      importFile.mutate(file);
    }
  }
  function handleStartOver(): void {
    setFile(null);
    preview.reset();
    importFile.reset();
  }
  const step = importStepOf({ file, preview, importFile });
  return <TransferView treeId={treeId} step={step} largestUploadBytes={familyTreeOverview.data?.largest_upload_bytes} onFileSelect={handleFileSelect} onImport={handleImport} onStartOver={handleStartOver} />;
}

interface ImportProgress {
  file: File | null;
  preview: UseMutationResult<ImportReport, Error, File>;
  importFile: UseMutationResult<ImportResult, Error, File>;
}

function importStepOf({ file, preview, importFile }: ImportProgress): ImportStep {
  if (file === null) {
    return { step: 'choose' };
  }
  if (importFile.isSuccess) {
    return { step: 'done', fileName: file.name, result: importFile.data };
  }
  if (preview.isSuccess) {
    return { step: 'review', fileName: file.name, report: preview.data, isImporting: importFile.isPending, importError: importFile.error };
  }
  if (preview.isError) {
    return { step: 'unreadable', fileName: file.name, error: preview.error };
  }
  return { step: 'reading', fileName: file.name };
}
