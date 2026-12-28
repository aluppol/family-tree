import type { ReactElement } from 'react';
import { Link } from 'react-router';
import type { FamilyTreeSummary, Refusal } from '../../api/types';
import { Button, EmptyState, ErrorState, Icon, LoadingState, PageContainer, PageHeader } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import { memberNamesOf } from '../../lib/memberNames';
import type { ListPaging } from '../../lib/paging';
import { treeHomePath } from '../../routePaths';
import styles from './FamilyTrees.module.scss';
import { StartFamilyTreeDialog } from './StartFamilyTreeDialog';

export type FamilyTreeListing = { status: 'loading' } | { status: 'error'; error: unknown; onRetry: () => void } | { status: 'ready'; familyTrees: readonly FamilyTreeSummary[] };

export interface FamilyTreeStartControls {
  startRefusal: Refusal | null;
  isDialogOpen: boolean;
  onOpenDialog: () => void;
  onCloseDialog: () => void;
}

export interface FamilyTreesViewProps {
  trees: FamilyTreeListing;
  paging: ListPaging;
  start: FamilyTreeStartControls;
}

export function FamilyTreesView({ trees, paging, start }: FamilyTreesViewProps): ReactElement {
  const t = useT();
  const newFamilyTreeButton = (
    <Button variant="primary" onClick={start.onOpenDialog}>
      <Icon name="plus" />
      {t('familyTrees.newFamilyTree')}
    </Button>
  );
  return (
    <PageContainer>
      <PageHeader title={t('familyTrees.title')} description={t('familyTrees.description')} actions={newFamilyTreeButton} />
      <FamilyTreeListingView trees={trees} paging={paging} />
      {start.isDialogOpen && <StartFamilyTreeDialog startRefusal={start.startRefusal} onClose={start.onCloseDialog} />}
    </PageContainer>
  );
}

function FamilyTreeListingView({ trees, paging }: { trees: FamilyTreeListing; paging: ListPaging }): ReactElement {
  const t = useT();
  switch (trees.status) {
    case 'loading':
      return <LoadingState label={t('familyTrees.loading')} />;
    case 'error':
      return <ErrorState error={trees.error} onRetry={trees.onRetry} />;
    case 'ready':
      return trees.familyTrees.length === 0 ? <NoFamilyTreesView /> : <FoundFamilyTreesView familyTrees={trees.familyTrees} paging={paging} />;
  }
}

function FoundFamilyTreesView({ familyTrees, paging }: { familyTrees: readonly FamilyTreeSummary[]; paging: ListPaging }): ReactElement {
  const t = useT();
  return (
    <>
      <ul className={styles.treeGrid} aria-label={t('familyTrees.listLabel')}>
        {familyTrees.map((familyTree) => (
          <li key={familyTree.id}>
            <FamilyTreeCardLink familyTree={familyTree} />
          </li>
        ))}
      </ul>
      {paging.hasMore && (
        <div className={styles.loadMore}>
          <Button onClick={paging.onLoadMore} aria-disabled={paging.isLoadingMore}>
            {paging.isLoadingMore ? t('familyTrees.loadingMore') : t('familyTrees.loadMore')}
          </Button>
        </div>
      )}
    </>
  );
}

function FamilyTreeCardLink({ familyTree }: { familyTree: FamilyTreeSummary }): ReactElement {
  const t = useT();
  const memberNames = memberNamesOf(familyTree, t);
  return (
    <Link to={treeHomePath(familyTree.id)} className={styles.treeCard}>
      <span className={styles.treeName}>{familyTree.name}</span>{' '}
      <span className={styles.peopleCount}>{t('familyTrees.peopleCount', { count: familyTree.people_count })}</span>{' '}
      {memberNames !== '' && <span className={styles.memberNames}>{memberNames}</span>}
    </Link>
  );
}

function NoFamilyTreesView(): ReactElement {
  const t = useT();
  return (
    <EmptyState title={t('familyTrees.emptyTitle')}>
      <p>{t('familyTrees.inviteHint')}</p>
    </EmptyState>
  );
}
