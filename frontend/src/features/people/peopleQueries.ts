import { type InfiniteData, type UseInfiniteQueryResult, type UseQueryResult, keepPreviousData, useInfiniteQuery, useQuery } from '@tanstack/react-query';
import { fetchPeoplePage } from '../../api/people';
import type { PeoplePage, PersonSummary } from '../../api/types';
import { firstPersonKey, peopleSearchKey } from '../../lib/queryKeys';

const PEOPLE_PAGE_SIZE = 50;

export function usePeopleSearch(treeId: number, search: string): UseInfiniteQueryResult<InfiniteData<PeoplePage, number>> {
  return useInfiniteQuery({
    queryKey: peopleSearchKey(treeId, search),
    queryFn: ({ pageParam }) => fetchPeoplePage(treeId, { search, offset: pageParam, limit: PEOPLE_PAGE_SIZE }),
    initialPageParam: 0,
    getNextPageParam: (lastPage) => lastPage.next_offset ?? undefined,
    placeholderData: keepPreviousData,
  });
}

export function useFirstPerson(treeId: number): UseQueryResult<PersonSummary | null> {
  return useQuery({ queryKey: firstPersonKey(treeId), queryFn: () => fetchFirstPerson(treeId) });
}

async function fetchFirstPerson(treeId: number): Promise<PersonSummary | null> {
  const firstPage = await fetchPeoplePage(treeId, { search: '', offset: 0, limit: 1 });
  return firstPage.results[0] ?? null;
}
