import type { ReactElement } from 'react';
import { Button } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import type { ListPaging } from '../../lib/paging';
import styles from './TreeSettings.module.scss';

export interface LoadMoreButtonProps {
  paging: ListPaging;
  label: string;
}

export function LoadMoreButton({ paging, label }: LoadMoreButtonProps): ReactElement | null {
  const t = useT();
  if (!paging.hasMore) {
    return null;
  }
  return (
    <div className={styles.loadMore}>
      <Button onClick={paging.onLoadMore} aria-disabled={paging.isLoadingMore}>
        {paging.isLoadingMore ? t('treeSettings.loadingMore') : label}
      </Button>
    </div>
  );
}
