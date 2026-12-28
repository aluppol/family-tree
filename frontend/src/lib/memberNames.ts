import type { FamilyTreeSummary } from '../api/types';
import type { Translate } from '../i18n/translate';

export function memberNamesOf(familyTreeSummary: FamilyTreeSummary, t: Translate): string {
  const listedNames = familyTreeSummary.member_full_names.map((memberFullName) => memberNameOf(memberFullName, t)).join(', ');
  const moreMemberCount = familyTreeSummary.member_count - familyTreeSummary.member_full_names.length;
  return moreMemberCount > 0 ? t('familyTrees.namesAndMore', { names: listedNames, count: moreMemberCount }) : listedNames;
}

export function memberNameOf(memberFullName: string | null, t: Translate): string {
  return memberFullName ?? t('familyTrees.unnamedMember');
}
