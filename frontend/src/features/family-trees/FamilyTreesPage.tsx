import type { InfiniteData, UseInfiniteQueryResult } from '@tanstack/react-query';
import { type ReactElement, useState } from 'react';
import type { FamilyTreeChoice } from '../../api/types';
import { useT } from '../../i18n/languageContext';
import { listPagingOf } from '../../lib/paging';
import { useFamilyTreeChoicePages } from '../family-tree/familyTreeQueries';
import { useDocumentTitle } from '../shell/useDocumentTitle';
import { type FamilyTreeListing, FamilyTreesView } from './FamilyTreesView';

type FamilyTreeChoicePages = UseInfiniteQueryResult<InfiniteData<FamilyTreeChoice, number>>;

export function FamilyTreesPage(): ReactElement {
  const t = useT();
  useDocumentTitle(t('familyTrees.title'));
  const familyTreeChoicePages = useFamilyTreeChoicePages();
  const [isStartDialogOpen, setIsStartDialogOpen] = useState(false);
  return (
    <FamilyTreesView
      trees={familyTreeListingOf(familyTreeChoicePages)}
      paging={listPagingOf(familyTreeChoicePages)}
      start={{
        startRefusal: familyTreeChoicePages.data?.pages[0]?.start_refusal ?? null,
        isDialogOpen: isStartDialogOpen,
        onOpenDialog: () => { setIsStartDialogOpen(true); },
        onCloseDialog: () => { setIsStartDialogOpen(false); },
      }}
    />
  );
}

function familyTreeListingOf(familyTreeChoicePages: FamilyTreeChoicePages): FamilyTreeListing {
  if (familyTreeChoicePages.isPending) {
    return { status: 'loading' };
  }
  if (familyTreeChoicePages.isError) {
    return { status: 'error', error: familyTreeChoicePages.error, onRetry: () => void familyTreeChoicePages.refetch() };
  }
  return { status: 'ready', familyTrees: familyTreeChoicePages.data.pages.flatMap((page) => page.results) };
}
