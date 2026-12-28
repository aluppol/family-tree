import { getJson, treeApiPath } from './client';
import type { FamilyChart } from './types';

export interface FamilyChartRequest {
  personId: number;
}

export function fetchFamilyChart(treeId: number, { personId }: FamilyChartRequest): Promise<FamilyChart> {
  return getJson<FamilyChart>(treeApiPath(treeId, `people/${String(personId)}/chart/`));
}
