import type { InfiniteData, UseInfiniteQueryResult } from '@tanstack/react-query';

export interface ListPaging {
  hasMore: boolean;
  isLoadingMore: boolean;
  onLoadMore: () => void;
}

export function listPagingOf<Page>(pages: UseInfiniteQueryResult<InfiniteData<Page, number>>): ListPaging {
  return {
    hasMore: pages.hasNextPage,
    isLoadingMore: pages.isFetchingNextPage,
    onLoadMore: () => void pages.fetchNextPage(),
  };
}
