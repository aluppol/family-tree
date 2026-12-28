import type { PeoplePageRequest } from '../api/people';
import type {
  AcceptedTreeInvitation,
  FamilyChart,
  FamilyTreeChoice,
  FamilyTreeOverview,
  FamilyTreeSummary,
  NewPersonLinkInput,
  NewPersonPartnershipInput,
  PageQueryInput,
  ParentLink,
  ParentLinkInput,
  ParentLinkKind,
  ParentRelation,
  PartnerRelation,
  Partnership,
  PartnershipInput,
  PartnershipTerms,
  PeoplePage,
  Person,
  PersonProfile,
  PersonSummary,
  Refusal,
  TreeGraph,
  TreeInvitationPreview,
  Viewer,
} from '../api/types';
import { FAKE_CLOCK_TIMESTAMP, FakeTreeSharing, INVITATION_NOT_FOUND } from './fakeSharing';
import { type FamilySeed, GUEST_VIEWER, type InvitationSeed, type StoredPerson } from './fixtures';

export type CandidateRelation = 'parent' | 'child' | 'partner';

interface VersionedPerson extends StoredPerson {
  updated_at: string;
}

interface InvitedTree {
  tree: FakeTree;
  invitation: InvitationSeed;
}

const MEGABYTE = 1024 * 1024;
const SANDBOX_UPLOAD_BYTES = 2 * MEGABYTE;
const MEMBER_UPLOAD_BYTES = 20 * MEGABYTE;
const FIRST_MEMBER_NAMES_ON_A_CARD = 3;
const MAX_TREES_PER_MEMBER = 5;
export const MEMBERS_ONLY: Refusal = { code: 'family_tree.members_only', message: 'Sharing and more family trees need your own account.' };
const START_LIMIT_REACHED: Refusal = { code: 'family_tree.start_limit_reached', message: 'Leave one family tree to start a new one.' };
const JOIN_LIMIT_REACHED: Refusal = { code: 'family_tree.join_limit_reached', message: 'Leave one family tree to join a new one.' };
const OWN_ACCOUNT_NEEDED: Refusal = { code: 'tree_invitation.needs_account', message: 'Sign in with your own account to join a family tree.' };

export class FakeFamilyBackend {
  private trees = new Map<number, FakeTree>();
  private lastOpenedTreeId: number | null = null;
  private lastId = 1000;
  private signedInViewer: Viewer = GUEST_VIEWER;

  seed(...seeds: readonly FamilySeed[]): void {
    this.trees = new Map(seeds.map((seed) => [seed.treeId, new FakeTree(seed, () => this.nextId())]));
    this.lastOpenedTreeId = null;
    this.signedInViewer = GUEST_VIEWER;
  }

  signIn(viewer: Viewer): void {
    this.signedInViewer = viewer;
  }

  viewer(): Viewer {
    return this.signedInViewer;
  }

  findTree(treeId: number): FakeTree | undefined {
    return this.trees.get(treeId);
  }

  getTree(treeId: number): FakeTree {
    const tree = this.findTree(treeId);
    if (tree === undefined) {
      throw new Error(`Fake backend has no family tree ${String(treeId)}.`);
    }
    return tree;
  }

  findTreeOfViewer(treeId: number): FakeTree | undefined {
    return this.listTreesOfViewer().find((tree) => tree.id === treeId);
  }

  familyTreeChoice({ offset, limit }: PageQueryInput): FamilyTreeChoice {
    const treesOfViewer = this.listTreesOfViewer();
    const familyTreeSummaries = treesOfViewer.map((tree) => tree.familyTreeSummary()).sort(byNameThenId);
    const nextOffset = offset + limit < familyTreeSummaries.length ? offset + limit : null;
    const lastOpenedTree = treesOfViewer.find((tree) => tree.id === this.lastOpenedTreeId);
    return { count: familyTreeSummaries.length, next_offset: nextOffset, results: familyTreeSummaries.slice(offset, offset + limit), last_opened_tree_id: lastOpenedTree?.id ?? null, start_refusal: this.findStartRefusal() };
  }

  openFamilyTree(treeId: number): FamilyTreeOverview | undefined {
    const tree = this.findTreeOfViewer(treeId);
    if (tree !== undefined) {
      this.lastOpenedTreeId = treeId;
    }
    return tree?.familyTreeOverview();
  }

  findStartRefusal(): Refusal | null {
    if (this.signedInViewer.is_guest) {
      return MEMBERS_ONLY;
    }
    return this.listTreesOfViewer().length >= MAX_TREES_PER_MEMBER ? START_LIMIT_REACHED : null;
  }

  startFamilyTree(name: string): FamilyTreeOverview {
    const creator = { memberId: this.memberIdOfViewer(), username: this.signedInViewer.username, fullName: this.signedInViewer.display_name, inviterId: null, joinedAt: FAKE_CLOCK_TIMESTAMP };
    const tree = new FakeTree({ treeId: this.nextId(), name, people: [], parentLinks: [], partnerships: [], homePersonId: null, isSandbox: false, members: [creator], invitations: [], isTooLargeToShare: false }, () => this.nextId());
    this.trees.set(tree.id, tree);
    return tree.familyTreeOverview();
  }

  deleteFamilyTree(treeId: number): void {
    this.trees.delete(treeId);
  }

  findInvitationRefusal(token: string): Refusal | null {
    if (this.signedInViewer.is_guest) {
      return OWN_ACCOUNT_NEEDED;
    }
    const invitedTree = this.findInvitedTree(token);
    if (invitedTree === undefined) {
      return INVITATION_NOT_FOUND;
    }
    return invitedTree.tree.isTreeOf(this.signedInViewer) ? null : invitedTree.tree.sharing.findJoiningRefusal(invitedTree.invitation);
  }

  previewInvitation(token: string): TreeInvitationPreview {
    const { tree, invitation } = this.getInvitedTree(token);
    const { name, people_count: peopleCount } = tree.familyTreeOverview();
    const isMember = tree.isTreeOf(this.signedInViewer);
    return {
      tree_id: tree.id,
      tree_name: name,
      inviter_full_name: tree.sharing.inviterFullNameOf(invitation),
      people_count: peopleCount,
      expires_at: invitation.expiresAt,
      is_member: isMember,
      join_refusal: isMember ? null : this.findJoinRefusal(tree),
    };
  }

  findAcceptanceRefusal(token: string): Refusal | null {
    const invitationRefusal = this.findInvitationRefusal(token);
    if (invitationRefusal !== null) {
      return invitationRefusal;
    }
    const { tree } = this.getInvitedTree(token);
    return tree.isTreeOf(this.signedInViewer) ? null : this.findJoinRefusal(tree);
  }

  acceptInvitation(token: string): AcceptedTreeInvitation {
    const { tree, invitation } = this.getInvitedTree(token);
    if (!tree.isTreeOf(this.signedInViewer)) {
      tree.sharing.acceptInvitation(invitation, { memberId: this.memberIdOfViewer(), username: this.signedInViewer.username, fullName: this.signedInViewer.display_name });
    }
    return { tree_id: tree.id };
  }

  private nextId(): number {
    this.lastId += 1;
    return this.lastId;
  }

  private listTreesOfViewer(): FakeTree[] {
    return [...this.trees.values()].filter((tree) => tree.isTreeOf(this.signedInViewer));
  }

  private memberIdOfViewer(): number {
    const viewerMemberships = [...this.trees.values()].map((tree) => tree.sharing.findMembershipOf(this.signedInViewer));
    return viewerMemberships.find((membership) => membership !== undefined)?.memberId ?? this.nextId();
  }

  private findInvitedTree(token: string): InvitedTree | undefined {
    for (const tree of this.trees.values()) {
      const invitation = tree.sharing.findInvitationOfToken(token);
      if (invitation !== undefined) {
        return { tree, invitation };
      }
    }
    return undefined;
  }

  private getInvitedTree(token: string): InvitedTree {
    const invitedTree = this.findInvitedTree(token);
    if (invitedTree === undefined) {
      throw new Error(`Fake backend has no invitation link with the token ${token}.`);
    }
    return invitedTree;
  }

  private findJoinRefusal(tree: FakeTree): Refusal | null {
    return this.listTreesOfViewer().length >= MAX_TREES_PER_MEMBER ? JOIN_LIMIT_REACHED : tree.sharing.findSharingRefusal();
  }
}

export class FakeTree {
  readonly id: number;
  readonly sharing: FakeTreeSharing;
  private name: string;
  private readonly isSandbox: boolean;
  private readonly nextId: () => number;
  private people: Map<number, VersionedPerson>;
  private parentLinks: Map<number, ParentLink>;
  private partnerships: Map<number, Partnership>;
  private homePersonId: number | null;

  constructor(seed: FamilySeed, nextId: () => number) {
    this.id = seed.treeId;
    this.name = seed.name;
    this.isSandbox = seed.isSandbox;
    this.sharing = new FakeTreeSharing(seed, nextId);
    this.nextId = nextId;
    this.people = new Map(seed.people.map((person) => [person.id, { ...structuredClone(person), updated_at: this.nextVersion() }]));
    this.parentLinks = new Map(seed.parentLinks.map((link) => [link.id, { ...link }]));
    this.partnerships = new Map(seed.partnerships.map((partnership) => [partnership.id, structuredClone(partnership)]));
    this.homePersonId = seed.homePersonId;
  }

  isTreeOf(viewer: Viewer): boolean {
    return this.isSandbox ? viewer.is_guest : this.sharing.findMembershipOf(viewer) !== undefined;
  }

  familyTreeSummary(): FamilyTreeSummary {
    const memberFullNames = this.sharing.memberFullNames();
    return { id: this.id, name: this.name, is_sandbox: this.isSandbox, people_count: this.people.size, member_full_names: memberFullNames.slice(0, FIRST_MEMBER_NAMES_ON_A_CARD), member_count: memberFullNames.length };
  }

  familyTreeOverview(): FamilyTreeOverview {
    return {
      id: this.id,
      name: this.name,
      is_sandbox: this.isSandbox,
      home_person_id: this.homePersonId,
      people_count: this.people.size,
      largest_upload_bytes: this.isSandbox ? SANDBOX_UPLOAD_BYTES : MEMBER_UPLOAD_BYTES,
    };
  }

  rename(name: string): FamilyTreeOverview {
    this.name = name;
    return this.familyTreeOverview();
  }

  setHomePerson(personId: number | null): FamilyTreeOverview {
    this.homePersonId = personId;
    return this.familyTreeOverview();
  }

  listPeople({ search, offset, limit }: PeoplePageRequest): PeoplePage {
    const matches = [...this.people.values()].filter((person) => matchesSearch(person, search)).sort(bySurnameThenGivenNames);
    const nextOffset = offset + limit < matches.length ? offset + limit : null;
    return { count: matches.length, next_offset: nextOffset, results: matches.slice(offset, offset + limit).map(summaryOf) };
  }

  treeGraph(): TreeGraph {
    return {
      people: [...this.people.values()].map(summaryOf),
      parent_links: [...this.parentLinks.values()],
      partnerships: [...this.partnerships.values()],
    };
  }

  chart(personId: number): FamilyChart | undefined {
    if (!this.people.has(personId)) {
      return undefined;
    }
    return {
      focus_id: personId,
      people: [...this.people.values()].map(summaryOf),
      parent_links: [...this.parentLinks.values()],
      partnerships: [...this.partnerships.values()],
    };
  }

  person(personId: number): Person | undefined {
    const stored = this.people.get(personId);
    return stored === undefined ? undefined : this.detailOf(stored);
  }

  isCurrentVersion(personId: number, editedVersion: string): boolean {
    return this.people.get(personId)?.updated_at === editedVersion;
  }

  createPerson(profile: PersonProfile): Person {
    const id = this.nextId();
    const stored: VersionedPerson = { ...profile, id, has_photo: false, updated_at: this.nextVersion() };
    this.people.set(id, stored);
    return this.detailOf(stored);
  }

  updatePerson(personId: number, profile: PersonProfile): Person | undefined {
    const stored = this.people.get(personId);
    if (stored === undefined) {
      return undefined;
    }
    const updated: VersionedPerson = { ...stored, ...profile, updated_at: this.nextVersion() };
    this.people.set(personId, updated);
    return this.detailOf(updated);
  }

  deletePerson(personId: number): boolean {
    const existed = this.people.delete(personId);
    this.parentLinks = new Map([...this.parentLinks].filter(([, link]) => link.parent_id !== personId && link.child_id !== personId));
    this.partnerships = new Map([...this.partnerships].filter(([, partnership]) => !involves(partnership, personId)));
    this.homePersonId = this.homePersonId === personId ? null : this.homePersonId;
    return existed;
  }

  setPhotoPresence(personId: number, hasPhoto: boolean): boolean {
    const stored = this.people.get(personId);
    if (stored !== undefined) {
      this.people.set(personId, { ...stored, has_photo: hasPhoto });
    }
    return stored !== undefined;
  }

  candidates(personId: number, relation: CandidateRelation, search: string): PersonSummary[] {
    const excludedIds = new Set([personId, ...this.relatedIds(personId, relation)]);
    return [...this.people.values()]
      .filter((person) => !excludedIds.has(person.id) && matchesSearch(person, search))
      .sort(bySurnameThenGivenNames)
      .slice(0, 20)
      .map(summaryOf);
  }

  createParentLink(input: ParentLinkInput): ParentLink {
    const link: ParentLink = { id: this.nextId(), ...input };
    this.parentLinks.set(link.id, link);
    return link;
  }

  changeParentLinkKind(linkId: number, kind: ParentLinkKind): ParentLink | undefined {
    const link = this.parentLinks.get(linkId);
    if (link === undefined) {
      return undefined;
    }
    const changed = { ...link, kind };
    this.parentLinks.set(linkId, changed);
    return changed;
  }

  removeParentLink(linkId: number): boolean {
    return this.parentLinks.delete(linkId);
  }

  createPartnership(input: PartnershipInput): Partnership {
    const partnership: Partnership = { id: this.nextId(), ...input };
    this.partnerships.set(partnership.id, partnership);
    return partnership;
  }

  changePartnershipTerms(partnershipId: number, terms: PartnershipTerms): Partnership | undefined {
    const partnership = this.partnerships.get(partnershipId);
    if (partnership === undefined) {
      return undefined;
    }
    const changed = { ...partnership, terms };
    this.partnerships.set(partnershipId, changed);
    return changed;
  }

  removePartnership(partnershipId: number): boolean {
    return this.partnerships.delete(partnershipId);
  }

  addNewParent(childId: number, { person, kind }: NewPersonLinkInput): Person | undefined {
    return this.addNewRelative(childId, person, (parentId) => {
      this.createParentLink({ parent_id: parentId, child_id: childId, kind });
    });
  }

  addNewChild(parentId: number, { person, kind }: NewPersonLinkInput): Person | undefined {
    return this.addNewRelative(parentId, person, (childId) => {
      this.createParentLink({ parent_id: parentId, child_id: childId, kind });
    });
  }

  addNewSpouse(personId: number, { person, terms }: NewPersonPartnershipInput): Person | undefined {
    return this.addNewRelative(personId, person, (spouseId) => {
      this.createPartnership({ first_partner_id: personId, second_partner_id: spouseId, terms });
    });
  }

  private addNewRelative(personId: number, profile: PersonProfile, linkTo: (relativeId: number) => void): Person | undefined {
    if (!this.people.has(personId)) {
      return undefined;
    }
    const relative = this.createPerson(profile);
    linkTo(relative.id);
    return this.person(relative.id);
  }

  private nextVersion(): string {
    return `2027-01-05T18:00:00.${String(this.nextId()).padStart(6, '0')}Z`;
  }

  private relatedIds(personId: number, relation: CandidateRelation): number[] {
    const links = [...this.parentLinks.values()];
    if (relation === 'parent') {
      return links.filter((link) => link.child_id === personId).map((link) => link.parent_id);
    }
    return relation === 'child' ? links.filter((link) => link.parent_id === personId).map((link) => link.child_id) : [];
  }

  private detailOf(stored: VersionedPerson): Person {
    const links = [...this.parentLinks.values()];
    return {
      ...stored,
      parents: links.filter((link) => link.child_id === stored.id).map((link) => this.parentRelation(link, link.parent_id)),
      children: links.filter((link) => link.parent_id === stored.id).map((link) => this.parentRelation(link, link.child_id)),
      partnerships: [...this.partnerships.values()].filter((partnership) => involves(partnership, stored.id)).map((partnership) => this.partnerRelation(partnership, stored.id)),
    };
  }

  private parentRelation(link: ParentLink, relativeId: number): ParentRelation {
    return { link_id: link.id, kind: link.kind, person: this.summary(relativeId) };
  }

  private partnerRelation(partnership: Partnership, personId: number): PartnerRelation {
    const partnerId = partnership.first_partner_id === personId ? partnership.second_partner_id : partnership.first_partner_id;
    return { partnership_id: partnership.id, terms: partnership.terms, partner: this.summary(partnerId) };
  }

  private summary(personId: number): PersonSummary {
    const stored = this.people.get(personId);
    if (stored === undefined) {
      throw new Error(`Fake backend has no person ${String(personId)}.`);
    }
    return summaryOf(stored);
  }
}

function summaryOf(stored: StoredPerson): PersonSummary {
  return {
    id: stored.id,
    given_names: stored.given_names,
    surname: stored.surname,
    sex: stored.sex,
    birth_date: stored.birth.date,
    death_date: stored.death?.date ?? null,
    is_deceased: stored.death !== null,
    has_photo: stored.has_photo,
  };
}

function matchesSearch(person: StoredPerson, search: string): boolean {
  const needle = search.trim().toLowerCase();
  return person.given_names.toLowerCase().includes(needle) || person.surname.toLowerCase().includes(needle);
}

function bySurnameThenGivenNames(first: StoredPerson, second: StoredPerson): number {
  return first.surname.localeCompare(second.surname) || first.given_names.localeCompare(second.given_names) || first.id - second.id;
}

function byNameThenId(first: FamilyTreeSummary, second: FamilyTreeSummary): number {
  return first.name.toLowerCase().localeCompare(second.name.toLowerCase()) || first.id - second.id;
}

function involves(partnership: Partnership, personId: number): boolean {
  return partnership.first_partner_id === personId || partnership.second_partner_id === personId;
}
