import { useState } from 'react';
import { useNavigate } from 'react-router';
import { useT } from '../../i18n/languageContext';
import { treeHomePath } from '../../routePaths';
import { familyTreeNameFeedbackOf } from '../family-tree/familyTreeNameFeedback';
import { useStartFamilyTree } from '../family-tree/familyTreeQueries';

export interface FamilyTreeStart {
  name: string;
  nameError: string | undefined;
  requestError: Error | null;
  isPending: boolean;
  onNameChange: (name: string) => void;
  onSubmit: () => void;
}

export function useFamilyTreeStart(): FamilyTreeStart {
  const t = useT();
  const navigate = useNavigate();
  const startFamilyTree = useStartFamilyTree();
  const [name, setName] = useState('');
  function handleSubmit(): void {
    if (!startFamilyTree.isPending) {
      startFamilyTree.mutate(
        { name: name.trim() },
        {
          onSuccess: (familyTreeOverview) => {
            void navigate(treeHomePath(familyTreeOverview.id));
          },
        },
      );
    }
  }
  const familyTreeNameFeedback = familyTreeNameFeedbackOf(startFamilyTree, name, t);
  return {
    name,
    nameError: familyTreeNameFeedback.nameError,
    requestError: familyTreeNameFeedback.requestError,
    isPending: startFamilyTree.isPending,
    onNameChange: setName,
    onSubmit: handleSubmit,
  };
}
