import { describe, expect, it } from 'vitest';
import type { FamilyTreeChoice, FamilyTreeSummary } from '../api/types';
import { startingPathOf } from './startingPath';

interface StartingCase {
  situation: string;
  overrides: Partial<FamilyTreeChoice>;
  startingPath: string | null;
}

const HUXLEYS: FamilyTreeSummary = { id: 60, name: 'The Huxleys', is_sandbox: false, people_count: 2, member_full_names: ['Leonard Huxley'], member_count: 1 };
const WEDGWOODS: FamilyTreeSummary = { id: 70, name: 'The Wedgwoods', is_sandbox: false, people_count: 9, member_full_names: ['Josiah Wedgwood', 'Sarah Wedgwood'], member_count: 2 };
const DARWIN_SANDBOX: FamilyTreeSummary = { id: 40, name: 'The Darwins', is_sandbox: true, people_count: 5, member_full_names: [], member_count: 0 };

const SEVERAL_TREES_NONE_OPENED: FamilyTreeChoice = { count: 2, next_offset: null, results: [HUXLEYS, WEDGWOODS], last_opened_tree_id: null, start_refusal: null };

const STARTING_CASES: StartingCase[] = [
  { situation: 'the tree opened last', overrides: { last_opened_tree_id: 70 }, startingPath: '/trees/70' },
  { situation: 'the only tree, when none was opened yet', overrides: { count: 1, results: [HUXLEYS] }, startingPath: '/trees/60' },
  { situation: 'the family trees page, when several trees were never opened', overrides: {}, startingPath: '/trees' },
  { situation: 'nowhere, so the start form shows, without any tree', overrides: { count: 0, results: [] }, startingPath: null },
  {
    situation: 'a guest’s sandbox',
    overrides: { count: 1, results: [DARWIN_SANDBOX], last_opened_tree_id: 40, start_refusal: { code: 'family_tree.members_only', message: 'Sharing and more family trees need your own account.' } },
    startingPath: '/trees/40',
  },
];

describe('startingPathOf', () => {
  it.each(STARTING_CASES)('starts at $situation', ({ overrides, startingPath }) => {
    expect(startingPathOf({ ...SEVERAL_TREES_NONE_OPENED, ...overrides })).toBe(startingPath);
  });
});
