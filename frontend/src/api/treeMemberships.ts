import { deleteResource, getJson, postJsonForNoContent, treeApiPath } from './client';
import type { HandOverInput, PageQueryInput, TreeMembershipOverview } from './types';

export function fetchTreeMembershipOverview(treeId: number, { offset, limit }: PageQueryInput): Promise<TreeMembershipOverview> {
  return getJson<TreeMembershipOverview>(treeApiPath(treeId, 'members/'), { offset, limit });
}

export function removeMember(treeId: number, memberId: number): Promise<void> {
  return deleteResource(treeApiPath(treeId, `members/${String(memberId)}/`));
}

export function leaveFamilyTree(treeId: number): Promise<void> {
  return deleteResource(treeApiPath(treeId, 'membership/'));
}

export function handOverFamilyTree(treeId: number, handOverInput: HandOverInput): Promise<void> {
  return postJsonForNoContent(treeApiPath(treeId, 'membership/hand-over/'), handOverInput);
}
