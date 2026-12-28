import { useState } from 'react';
import type { FamilyTreeOverview } from '../../api/types';
import { useT } from '../../i18n/languageContext';
import { familyTreeNameFeedbackOf } from '../family-tree/familyTreeNameFeedback';
import { useRenameFamilyTree } from '../family-tree/familyTreeQueries';

export interface FamilyTreeRename {
  name: string;
  nameError: string | undefined;
  requestError: Error | null;
  isPending: boolean;
  onNameChange: (name: string) => void;
  onSubmit: () => void;
}

export function useFamilyTreeRename(familyTreeOverview: FamilyTreeOverview): FamilyTreeRename {
  const t = useT();
  const renameFamilyTree = useRenameFamilyTree(familyTreeOverview.id);
  const [name, setName] = useState(familyTreeOverview.name);
  function handleSubmit(): void {
    if (!renameFamilyTree.isPending) {
      renameFamilyTree.mutate({ name: name.trim() }, { onSuccess: (renamedFamilyTree) => { setName(renamedFamilyTree.name); } });
    }
  }
  const familyTreeNameFeedback = familyTreeNameFeedbackOf(renameFamilyTree, name, t);
  return {
    name,
    nameError: familyTreeNameFeedback.nameError,
    requestError: familyTreeNameFeedback.requestError,
    isPending: renameFamilyTree.isPending,
    onNameChange: setName,
    onSubmit: handleSubmit,
  };
}
