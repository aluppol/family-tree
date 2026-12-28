import type { FamilyTreeChoice } from '../api/types';
import { FAMILY_TREES_PATH, treeHomePath } from '../routePaths';

export function startingPathOf(familyTreeChoice: FamilyTreeChoice): string | null {
  const startingTreeId = familyTreeChoice.last_opened_tree_id ?? findOnlyTreeId(familyTreeChoice);
  if (startingTreeId !== null) {
    return treeHomePath(startingTreeId);
  }
  return familyTreeChoice.count === 0 ? null : FAMILY_TREES_PATH;
}

function findOnlyTreeId(familyTreeChoice: FamilyTreeChoice): number | null {
  return familyTreeChoice.count === 1 ? (familyTreeChoice.results[0]?.id ?? null) : null;
}
