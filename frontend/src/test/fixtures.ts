import type { GenealogicalDate, ParentLink, Partnership, PersonProfile, Sex, Viewer } from '../api/types';

export interface StoredPerson extends PersonProfile {
  id: number;
  has_photo: boolean;
}

export interface MemberSeed {
  memberId: number;
  username: string;
  fullName: string | null;
  inviterId: number | null;
  joinedAt: string;
}

export interface InvitationSeed {
  invitationId: number;
  inviterId: number;
  expiresAt: string;
  acceptedAt: string | null;
}

export interface FamilySeed {
  treeId: number;
  name: string;
  people: StoredPerson[];
  parentLinks: ParentLink[];
  partnerships: Partnership[];
  homePersonId: number | null;
  isSandbox: boolean;
  members: MemberSeed[];
  invitations: InvitationSeed[];
  isTooLargeToShare: boolean;
}

export const GUEST_VIEWER: Viewer = { username: 'guest', display_name: 'Demo Visitor', is_guest: true };

export const FRANCIS_GALTON: MemberSeed = { memberId: 500, username: 'francis', fullName: 'Francis Galton', inviterId: null, joinedAt: '2026-10-05T12:00:00Z' };

export const MEMBER_VIEWER: Viewer = viewerOf(FRANCIS_GALTON);

export const DARWIN_TREE_ID = 40;

export const DARWIN_TREE_PATH = `/trees/${String(DARWIN_TREE_ID)}`;

export const DARWIN_TREE_API_PATH = `/api/trees/${String(DARWIN_TREE_ID)}`;

export const DARWIN_IDS = { charles: 1, emma: 2, robert: 3, susannah: 4, william: 5 };

export const HUXLEY_TREE_ID = 60;

export const HUXLEY_TREE_PATH = `/trees/${String(HUXLEY_TREE_ID)}`;

export const HUXLEY_IDS = { thomas: 61, henrietta: 62 };

export const HUXLEY_MEMBERS: Readonly<Record<'leonard' | 'unnamed' | 'julian' | 'aldous' | 'francis', MemberSeed>> = {
  leonard: { memberId: 601, username: 'leonard', fullName: 'Leonard Huxley', inviterId: null, joinedAt: '2026-11-02T12:00:00Z' },
  unnamed: { memberId: 602, username: 'trev', fullName: null, inviterId: 601, joinedAt: '2026-11-09T12:00:00Z' },
  julian: { memberId: 603, username: 'julian', fullName: 'Julian Huxley', inviterId: 601, joinedAt: '2026-11-16T12:00:00Z' },
  aldous: { memberId: 604, username: 'aldous', fullName: 'Aldous Huxley', inviterId: 603, joinedAt: '2026-11-23T12:00:00Z' },
  francis: { ...FRANCIS_GALTON, inviterId: 603, joinedAt: '2026-11-30T12:00:00Z' },
};

export const HUXLEY_INVITATION_IDS = { byLeonard: 71, byUnnamed: 72, byJulian: 73, byAldous: 74, expiredByLeonard: 75, usedByLeonard: 76 };

const INVITATION_TOKEN_LENGTH = 43;

export function viewerOf(member: MemberSeed): Viewer {
  return { username: member.username, display_name: member.fullName ?? member.username, is_guest: false };
}

export function invitationTokenOf(invitationId: number): string {
  return `invitation-${String(invitationId)}-`.padEnd(INVITATION_TOKEN_LENGTH, 'x');
}

export function exactDate(year: number, month: number | null = null, day: number | null = null): GenealogicalDate {
  return { qualifier: 'exact', value: { year, month, day }, until: null };
}

export interface PersonBasics {
  id: number;
  givenNames: string;
  surname: string;
  sex?: Sex;
}

export function storedPerson({ id, givenNames, surname, sex = 'unknown' }: PersonBasics): StoredPerson {
  return {
    id,
    given_names: givenNames,
    surname,
    sex,
    birth: { date: null, place: '' },
    death: null,
    biography: '',
    has_photo: false,
  };
}

export function namedProfile(givenNames: string, surname: string, sex: Sex = 'unknown'): PersonProfile {
  return { given_names: givenNames, surname, sex, birth: { date: null, place: '' }, death: null, biography: '' };
}

export function emptyFamily(): FamilySeed {
  return { treeId: DARWIN_TREE_ID, name: 'Family tree', people: [], parentLinks: [], partnerships: [], homePersonId: null, isSandbox: false, members: [FRANCIS_GALTON], invitations: [], isTooLargeToShare: false };
}

export function darwinFamily(): FamilySeed {
  return {
    treeId: DARWIN_TREE_ID,
    name: 'The Darwins',
    people: [darwinCharles(), darwinEmma(), darwinRobert(), darwinSusannah(), darwinWilliam()],
    parentLinks: [
      { id: 11, parent_id: DARWIN_IDS.robert, child_id: DARWIN_IDS.charles, kind: 'birth' },
      { id: 12, parent_id: DARWIN_IDS.susannah, child_id: DARWIN_IDS.charles, kind: 'birth' },
      { id: 13, parent_id: DARWIN_IDS.charles, child_id: DARWIN_IDS.william, kind: 'birth' },
      { id: 14, parent_id: DARWIN_IDS.emma, child_id: DARWIN_IDS.william, kind: 'birth' },
    ],
    partnerships: [
      {
        id: 21,
        first_partner_id: DARWIN_IDS.charles,
        second_partner_id: DARWIN_IDS.emma,
        terms: { kind: 'marriage', start: { date: exactDate(1839, 1, 29), place: 'Maer' }, end: null },
      },
    ],
    homePersonId: DARWIN_IDS.charles,
    isSandbox: true,
    members: [],
    invitations: [],
    isTooLargeToShare: false,
  };
}

export function memberDarwinFamily(): FamilySeed {
  return { ...darwinFamily(), isSandbox: false, members: [FRANCIS_GALTON] };
}

export function huxleyFamily(): FamilySeed {
  return {
    treeId: HUXLEY_TREE_ID,
    name: 'The Huxleys',
    people: [
      storedPerson({ id: HUXLEY_IDS.thomas, givenNames: 'Thomas Henry', surname: 'Huxley', sex: 'male' }),
      storedPerson({ id: HUXLEY_IDS.henrietta, givenNames: 'Henrietta', surname: 'Heathorn', sex: 'female' }),
    ],
    parentLinks: [],
    partnerships: [],
    homePersonId: HUXLEY_IDS.thomas,
    isSandbox: false,
    members: [HUXLEY_MEMBERS.leonard, HUXLEY_MEMBERS.unnamed, HUXLEY_MEMBERS.julian, HUXLEY_MEMBERS.aldous, HUXLEY_MEMBERS.francis],
    invitations: [
      { invitationId: HUXLEY_INVITATION_IDS.byLeonard, inviterId: HUXLEY_MEMBERS.leonard.memberId, expiresAt: '2027-01-08T12:00:00Z', acceptedAt: null },
      { invitationId: HUXLEY_INVITATION_IDS.byUnnamed, inviterId: HUXLEY_MEMBERS.unnamed.memberId, expiresAt: '2027-01-09T12:00:00Z', acceptedAt: null },
      { invitationId: HUXLEY_INVITATION_IDS.byJulian, inviterId: HUXLEY_MEMBERS.julian.memberId, expiresAt: '2027-01-10T12:00:00Z', acceptedAt: null },
      { invitationId: HUXLEY_INVITATION_IDS.byAldous, inviterId: HUXLEY_MEMBERS.aldous.memberId, expiresAt: '2027-01-11T12:00:00Z', acceptedAt: null },
      { invitationId: HUXLEY_INVITATION_IDS.expiredByLeonard, inviterId: HUXLEY_MEMBERS.leonard.memberId, expiresAt: '2027-01-05T12:00:00Z', acceptedAt: null },
      { invitationId: HUXLEY_INVITATION_IDS.usedByLeonard, inviterId: HUXLEY_MEMBERS.leonard.memberId, expiresAt: '2027-01-07T12:00:00Z', acceptedAt: '2027-01-02T12:00:00Z' },
    ],
    isTooLargeToShare: false,
  };
}

function darwinCharles(): StoredPerson {
  return {
    ...storedPerson({ id: DARWIN_IDS.charles, givenNames: 'Charles Robert', surname: 'Darwin', sex: 'male' }),
    birth: { date: exactDate(1809, 2, 12), place: 'Shrewsbury, Shropshire' },
    death: { date: exactDate(1882, 4, 19), place: 'Downe, Kent' },
    biography: 'Naturalist.\nAuthor of On the Origin of Species.',
    has_photo: true,
  };
}

function darwinEmma(): StoredPerson {
  return {
    ...storedPerson({ id: DARWIN_IDS.emma, givenNames: 'Emma', surname: 'Wedgwood', sex: 'female' }),
    birth: { date: exactDate(1808, 5, 2), place: 'Maer Hall, Staffordshire' },
    death: { date: exactDate(1896, 10, 2), place: 'Downe, Kent' },
  };
}

function darwinRobert(): StoredPerson {
  return {
    ...storedPerson({ id: DARWIN_IDS.robert, givenNames: 'Robert Waring', surname: 'Darwin', sex: 'male' }),
    birth: { date: exactDate(1766, 5, 30), place: 'Lichfield' },
    death: { date: exactDate(1848, 11, 13), place: 'Shrewsbury' },
  };
}

function darwinSusannah(): StoredPerson {
  return {
    ...storedPerson({ id: DARWIN_IDS.susannah, givenNames: 'Susannah', surname: 'Wedgwood', sex: 'female' }),
    birth: { date: { qualifier: 'about', value: { year: 1765, month: null, day: null }, until: null }, place: '' },
    death: { date: exactDate(1817, 7, 15), place: 'Shrewsbury' },
  };
}

function darwinWilliam(): StoredPerson {
  return {
    ...storedPerson({ id: DARWIN_IDS.william, givenNames: 'William Erasmus', surname: 'Darwin', sex: 'male' }),
    birth: { date: exactDate(1839, 12, 27), place: 'London' },
  };
}
