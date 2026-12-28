import { type DefaultBodyType, type HttpHandler, HttpResponse, http } from 'msw';
import type {
  ApiErrorBody,
  FamilyTreeNameInput,
  FamilyTreeOverview,
  HandOverInput,
  ImportReport,
  ImportResult,
  NewPersonLinkInput,
  NewPersonPartnershipInput,
  PageQueryInput,
  ParentLinkInput,
  ParentLinkKind,
  PartnershipInput,
  PartnershipTerms,
  Person,
  PersonChangeInput,
  PersonProfile,
  Refusal,
  TreeInvitationTokenInput,
} from '../api/types';
import { type CandidateRelation, type FakeFamilyBackend, type FakeTree, MEMBERS_ONLY } from './fakeBackend';

interface TreeParams {
  treeId: string;
}

interface PersonParams extends TreeParams {
  personId: string;
}

interface ItemParams extends TreeParams {
  itemId: string;
}

interface MemberParams extends TreeParams {
  memberId: string;
}

const NOT_FOUND = { code: 'route.not_found', message: 'Nothing was found at this address.' };
const FAMILY_TREE_NOT_FOUND = { code: 'family_tree.not_found', message: 'This family tree does not exist, or you are not one of its members.' };
const PERSON_CHANGED_MEANWHILE = { code: 'person.changed_meanwhile', message: 'Someone changed this person while you were editing; reload to see the change.' };
const FAMILY_TREE_NAME_INVALID = { code: 'family_tree.name_invalid', message: "A family tree's name has 1 to 80 characters." };
const LONGEST_FAMILY_TREE_NAME = 80;
const STATUS_BY_REFUSAL_CODE: Readonly<Record<string, number>> = {
  'family_tree.members_only': 403,
  'family_tree.start_limit_reached': 400,
  'family_tree.join_limit_reached': 400,
  'family_tree.has_other_members': 400,
  'family_tree.too_large_to_share': 400,
  'tree_membership.not_found': 404,
  'tree_membership.not_below_in_invite_chain': 403,
  'tree_membership.creator_must_hand_over': 400,
  'tree_membership.creator_only': 403,
  'tree_membership.self_hand_over': 400,
  'tree_invitation.not_found': 404,
  'tree_invitation.not_below_in_invite_chain': 403,
  'tree_invitation.needs_account': 403,
  'tree_invitation.used': 400,
  'tree_invitation.expired': 400,
};

const SAMPLE_IMPORT_REPORT: ImportReport = {
  people_count: 3,
  parent_link_count: 2,
  partnership_count: 1,
  photo_count: 0,
  skipped: [{ location: 'line 42', reason: 'Unknown tag _MILT was ignored.' }],
  skipped_count: 1,
};

export function familyHandlers(backend: FakeFamilyBackend): HttpHandler[] {
  return [
    ...viewerHandlers(backend),
    ...familyTreeHandlers(backend),
    ...membershipHandlers(backend),
    ...invitationHandlers(backend),
    ...joinHandlers(backend),
    ...peopleHandlers(backend),
    ...candidateHandlers(backend),
    ...photoHandlers(backend),
    ...parentLinkHandlers(backend),
    ...partnershipHandlers(backend),
    ...newRelativeHandlers(backend),
    ...gedcomHandlers(backend),
  ];
}

export function apiErrorResponse(status: number, error: Omit<ApiErrorBody['error'], 'fields'> & { fields?: Record<string, string[]> }): HttpResponse<ApiErrorBody> {
  return HttpResponse.json<ApiErrorBody>({ error: { fields: {}, ...error } }, { status });
}

function viewerHandlers(backend: FakeFamilyBackend): HttpHandler[] {
  return [http.get('/api/me/', () => HttpResponse.json(backend.viewer()))];
}

function familyTreeHandlers(backend: FakeFamilyBackend): HttpHandler[] {
  return [
    http.get('/api/trees/', ({ request }) => {
      const query = new URL(request.url).searchParams;
      return HttpResponse.json(backend.familyTreeChoice({ offset: Number(query.get('offset') ?? 0), limit: Number(query.get('limit') ?? 50) }));
    }),
    http.post<never, FamilyTreeNameInput>('/api/trees/', async ({ request }) => {
      const { name } = await request.json();
      return familyTreeStartAnswer(backend, name);
    }),
    http.get<TreeParams>('/api/trees/:treeId/', ({ params }) => familyTreeFound(backend.openFamilyTree(Number(params.treeId)))),
    http.put<TreeParams, FamilyTreeNameInput>('/api/trees/:treeId/', async ({ params, request }) => {
      const { name } = await request.json();
      return inTree(backend, params, (tree) => familyTreeRenameAnswer(tree, name));
    }),
    http.delete<TreeParams>('/api/trees/:treeId/', ({ params }) =>
      inMemberTree(backend, params, (tree) => commandAnswer(tree.sharing.findDeletionRefusal(), () => { backend.deleteFamilyTree(tree.id); })),
    ),
    http.get<TreeParams>('/api/trees/:treeId/graph/', ({ params }) => inTree(backend, params, (tree) => HttpResponse.json(tree.treeGraph()))),
    http.put<TreeParams, { person_id: number | null }>('/api/trees/:treeId/home-person/', async ({ params, request }) => {
      const { person_id: personId } = await request.json();
      return inTree(backend, params, (tree) => HttpResponse.json(tree.setHomePerson(personId)));
    }),
  ];
}

function membershipHandlers(backend: FakeFamilyBackend): HttpHandler[] {
  return [
    http.get<TreeParams>('/api/trees/:treeId/members/', ({ params, request }) =>
      inMemberTree(backend, params, (tree, viewerMemberId) => HttpResponse.json(tree.sharing.membershipOverview(viewerMemberId, pageQueryOf(request)))),
    ),
    http.delete<MemberParams>('/api/trees/:treeId/members/:memberId/', ({ params }) =>
      inMemberTree(backend, params, (tree, viewerMemberId) => {
        const memberId = Number(params.memberId);
        return commandAnswer(tree.sharing.findRemovalRefusal(viewerMemberId, memberId), () => { tree.sharing.endMembership(memberId); });
      }),
    ),
    http.delete<TreeParams>('/api/trees/:treeId/membership/', ({ params }) =>
      inMemberTree(backend, params, (tree, viewerMemberId) => commandAnswer(tree.sharing.findLeavingRefusal(viewerMemberId), () => { tree.sharing.endMembership(viewerMemberId); })),
    ),
    http.post<TreeParams, HandOverInput>('/api/trees/:treeId/membership/hand-over/', async ({ params, request }) => {
      const { member_id: memberId } = await request.json();
      return inMemberTree(backend, params, (tree, viewerMemberId) =>
        commandAnswer(tree.sharing.findHandOverRefusal(viewerMemberId, memberId), () => { tree.sharing.handOverAndLeave(viewerMemberId, memberId); }),
      );
    }),
  ];
}

function invitationHandlers(backend: FakeFamilyBackend): HttpHandler[] {
  return [
    http.get<TreeParams>('/api/trees/:treeId/invitations/', ({ params, request }) =>
      inMemberTree(backend, params, (tree, viewerMemberId) => HttpResponse.json(tree.sharing.invitationPage(viewerMemberId, pageQueryOf(request)))),
    ),
    http.post<TreeParams>('/api/trees/:treeId/invitations/', ({ params }) =>
      inMemberTree(backend, params, (tree, viewerMemberId) => {
        const sharingRefusal = tree.sharing.findSharingRefusal();
        return sharingRefusal === null ? HttpResponse.json(tree.sharing.inviteRelative(viewerMemberId), { status: 201 }) : refusalResponse(sharingRefusal);
      }),
    ),
    http.delete<ItemParams>('/api/trees/:treeId/invitations/:itemId/', ({ params }) =>
      inMemberTree(backend, params, (tree, viewerMemberId) => {
        const invitationId = Number(params.itemId);
        return commandAnswer(tree.sharing.findCancellingRefusal(viewerMemberId, invitationId), () => { tree.sharing.cancelInvitation(invitationId); });
      }),
    ),
  ];
}

function joinHandlers(backend: FakeFamilyBackend): HttpHandler[] {
  return [
    http.post<never, TreeInvitationTokenInput>('/api/invitations/lookup/', async ({ request }) => {
      const { token } = await request.json();
      const invitationRefusal = backend.findInvitationRefusal(token);
      return invitationRefusal === null ? HttpResponse.json(backend.previewInvitation(token)) : refusalResponse(invitationRefusal);
    }),
    http.post<never, TreeInvitationTokenInput>('/api/invitations/acceptance/', async ({ request }) => {
      const { token } = await request.json();
      const acceptanceRefusal = backend.findAcceptanceRefusal(token);
      return acceptanceRefusal === null ? HttpResponse.json(backend.acceptInvitation(token)) : refusalResponse(acceptanceRefusal);
    }),
  ];
}

function peopleHandlers(backend: FakeFamilyBackend): HttpHandler[] {
  return [
    http.get<TreeParams>('/api/trees/:treeId/people/', ({ params, request }) => {
      const query = new URL(request.url).searchParams;
      const pageRequest = { search: query.get('search') ?? '', offset: Number(query.get('offset') ?? 0), limit: Number(query.get('limit') ?? 50) };
      return inTree(backend, params, (tree) => HttpResponse.json(tree.listPeople(pageRequest)));
    }),
    http.post<TreeParams, PersonProfile>('/api/trees/:treeId/people/', async ({ params, request }) => {
      const profile = await request.json();
      return inTree(backend, params, (tree) => HttpResponse.json(tree.createPerson(profile), { status: 201 }));
    }),
    http.get<PersonParams>('/api/trees/:treeId/people/:personId/', ({ params }) => inTree(backend, params, (tree) => found(tree.person(Number(params.personId))))),
    http.put<PersonParams, PersonChangeInput>('/api/trees/:treeId/people/:personId/', async ({ params, request }) => {
      const change = await request.json();
      return inTree(backend, params, (tree) => personChangeAnswer(tree, Number(params.personId), change));
    }),
    http.delete<PersonParams>('/api/trees/:treeId/people/:personId/', ({ params }) => inTree(backend, params, (tree) => deleted(tree.deletePerson(Number(params.personId))))),
    http.get<PersonParams>('/api/trees/:treeId/people/:personId/chart/', ({ params }) => inTree(backend, params, (tree) => found(tree.chart(Number(params.personId))))),
  ];
}

function candidateHandlers(backend: FakeFamilyBackend): HttpHandler[] {
  const relations: CandidateRelation[] = ['parent', 'child', 'partner'];
  return relations.map((relation) =>
    http.get<PersonParams>(`/api/trees/:treeId/people/:personId/${relation}-candidates/`, ({ params, request }) => {
      const search = new URL(request.url).searchParams.get('search') ?? '';
      return inTree(backend, params, (tree) => HttpResponse.json(tree.candidates(Number(params.personId), relation, search)));
    }),
  );
}

function photoHandlers(backend: FakeFamilyBackend): HttpHandler[] {
  return [
    http.put<PersonParams>('/api/trees/:treeId/people/:personId/photo/', ({ params }) => inTree(backend, params, (tree) => deleted(tree.setPhotoPresence(Number(params.personId), true)))),
    http.delete<PersonParams>('/api/trees/:treeId/people/:personId/photo/', ({ params }) => inTree(backend, params, (tree) => deleted(tree.setPhotoPresence(Number(params.personId), false)))),
  ];
}

function parentLinkHandlers(backend: FakeFamilyBackend): HttpHandler[] {
  return [
    http.post<TreeParams, ParentLinkInput>('/api/trees/:treeId/parent-links/', async ({ params, request }) => {
      const input = await request.json();
      return inTree(backend, params, (tree) => HttpResponse.json(tree.createParentLink(input), { status: 201 }));
    }),
    http.put<ItemParams, { kind: ParentLinkKind }>('/api/trees/:treeId/parent-links/:itemId/', async ({ params, request }) => {
      const { kind } = await request.json();
      return inTree(backend, params, (tree) => found(tree.changeParentLinkKind(Number(params.itemId), kind)));
    }),
    http.delete<ItemParams>('/api/trees/:treeId/parent-links/:itemId/', ({ params }) => inTree(backend, params, (tree) => deleted(tree.removeParentLink(Number(params.itemId))))),
  ];
}

function partnershipHandlers(backend: FakeFamilyBackend): HttpHandler[] {
  return [
    http.post<TreeParams, PartnershipInput>('/api/trees/:treeId/partnerships/', async ({ params, request }) => {
      const input = await request.json();
      return inTree(backend, params, (tree) => HttpResponse.json(tree.createPartnership(input), { status: 201 }));
    }),
    http.put<ItemParams, { terms: PartnershipTerms }>('/api/trees/:treeId/partnerships/:itemId/', async ({ params, request }) => {
      const { terms } = await request.json();
      return inTree(backend, params, (tree) => found(tree.changePartnershipTerms(Number(params.itemId), terms)));
    }),
    http.delete<ItemParams>('/api/trees/:treeId/partnerships/:itemId/', ({ params }) => inTree(backend, params, (tree) => deleted(tree.removePartnership(Number(params.itemId))))),
  ];
}

function newRelativeHandlers(backend: FakeFamilyBackend): HttpHandler[] {
  return [
    http.post<PersonParams, NewPersonLinkInput>('/api/trees/:treeId/people/:personId/parents/', async ({ params, request }) => {
      const input = await request.json();
      return inTree(backend, params, (tree) => created(tree.addNewParent(Number(params.personId), input)));
    }),
    http.post<PersonParams, NewPersonLinkInput>('/api/trees/:treeId/people/:personId/children/', async ({ params, request }) => {
      const input = await request.json();
      return inTree(backend, params, (tree) => created(tree.addNewChild(Number(params.personId), input)));
    }),
    http.post<PersonParams, NewPersonPartnershipInput>('/api/trees/:treeId/people/:personId/spouses/', async ({ params, request }) => {
      const input = await request.json();
      return inTree(backend, params, (tree) => created(tree.addNewSpouse(Number(params.personId), input)));
    }),
  ];
}

function gedcomHandlers(backend: FakeFamilyBackend): HttpHandler[] {
  return [
    http.post<TreeParams>('/api/trees/:treeId/gedcom/preview/', ({ params }) => inTree(backend, params, () => HttpResponse.json(SAMPLE_IMPORT_REPORT))),
    http.post<TreeParams>('/api/trees/:treeId/gedcom/import/', ({ params }) => inTree(backend, params, (tree) => HttpResponse.json(importInto(tree), { status: 201 }))),
  ];
}

function inTree<Body extends DefaultBodyType>(backend: FakeFamilyBackend, params: TreeParams, answer: (tree: FakeTree) => HttpResponse<Body>): HttpResponse<Body | ApiErrorBody> {
  const tree = backend.findTreeOfViewer(Number(params.treeId));
  return tree === undefined ? apiErrorResponse(404, FAMILY_TREE_NOT_FOUND) : answer(tree);
}

function inMemberTree<Body extends DefaultBodyType>(backend: FakeFamilyBackend, params: TreeParams, answer: (tree: FakeTree, viewerMemberId: number) => HttpResponse<Body>): HttpResponse<Body | ApiErrorBody> {
  return inTree<Body | ApiErrorBody>(backend, params, (tree) => {
    const viewerMembership = tree.sharing.findMembershipOf(backend.viewer());
    return viewerMembership === undefined ? refusalResponse(MEMBERS_ONLY) : answer(tree, viewerMembership.memberId);
  });
}

function pageQueryOf(request: Request): PageQueryInput {
  const query = new URL(request.url).searchParams;
  return { offset: Number(query.get('offset') ?? 0), limit: Number(query.get('limit') ?? 50) };
}

function commandAnswer(refusal: Refusal | null, command: () => void): HttpResponse<null | ApiErrorBody> {
  if (refusal !== null) {
    return refusalResponse(refusal);
  }
  command();
  return new HttpResponse(null, { status: 204 });
}

function refusalResponse(refusal: Refusal): HttpResponse<ApiErrorBody> {
  return apiErrorResponse(STATUS_BY_REFUSAL_CODE[refusal.code] ?? 400, refusal);
}

function familyTreeFound<Body extends object>(body: Body | undefined): HttpResponse<Body | ApiErrorBody> {
  return body === undefined ? apiErrorResponse(404, FAMILY_TREE_NOT_FOUND) : HttpResponse.json(body);
}

function familyTreeStartAnswer(backend: FakeFamilyBackend, name: string): HttpResponse<FamilyTreeOverview | ApiErrorBody> {
  if (!isFamilyTreeName(name)) {
    return familyTreeNameRefusal();
  }
  const startRefusal = backend.findStartRefusal();
  if (startRefusal !== null) {
    return refusalResponse(startRefusal);
  }
  return HttpResponse.json(backend.startFamilyTree(name), { status: 201 });
}

function familyTreeRenameAnswer(tree: FakeTree, name: string): HttpResponse<FamilyTreeOverview | ApiErrorBody> {
  if (!isFamilyTreeName(name)) {
    return familyTreeNameRefusal();
  }
  return HttpResponse.json(tree.rename(name));
}

function familyTreeNameRefusal(): HttpResponse<ApiErrorBody> {
  return apiErrorResponse(400, { ...FAMILY_TREE_NAME_INVALID, fields: { name: [FAMILY_TREE_NAME_INVALID.message] } });
}

function isFamilyTreeName(name: string): boolean {
  return name !== '' && name === name.trim() && name.length <= LONGEST_FAMILY_TREE_NAME;
}

function personChangeAnswer(tree: FakeTree, personId: number, { updated_at: editedVersion, ...profile }: PersonChangeInput): HttpResponse<Person | ApiErrorBody> {
  if (tree.person(personId) !== undefined && !tree.isCurrentVersion(personId, editedVersion)) {
    return apiErrorResponse(409, PERSON_CHANGED_MEANWHILE);
  }
  return found(tree.updatePerson(personId, profile));
}

function importInto(tree: FakeTree): ImportResult {
  const firstImported = tree.createPerson(importedProfile('Josiah', 'Wedgwood'));
  tree.createPerson(importedProfile('Sarah', 'Wedgwood'));
  tree.createPerson(importedProfile('Susannah', 'Wedgwood'));
  return { ...SAMPLE_IMPORT_REPORT, home_person_id: firstImported.id };
}

function importedProfile(givenNames: string, surname: string): PersonProfile {
  return { given_names: givenNames, surname, sex: 'unknown', birth: { date: null, place: '' }, death: null, biography: '' };
}

function found<Body extends object>(body: Body | undefined): HttpResponse<Body | ApiErrorBody> {
  return body === undefined ? apiErrorResponse(404, NOT_FOUND) : HttpResponse.json(body);
}

function created<Body extends object>(body: Body | undefined): HttpResponse<Body | ApiErrorBody> {
  return body === undefined ? apiErrorResponse(404, NOT_FOUND) : HttpResponse.json(body, { status: 201 });
}

function deleted(existed: boolean): HttpResponse<null | ApiErrorBody> {
  return existed ? new HttpResponse(null, { status: 204 }) : apiErrorResponse(404, NOT_FOUND);
}
