import { cleanup, screen, waitFor } from '@testing-library/react';
import { HttpResponse, http } from 'msw';
import { afterEach, expect, onTestFinished, test, vi } from 'vitest';
import { JOIN_TOKEN_KEY } from '../../lib/joinToken';
import { JOIN_PATH, joinPath } from '../../routePaths';
import { type FamilySeed, HUXLEY_IDS, HUXLEY_INVITATION_IDS, HUXLEY_MEMBERS, HUXLEY_TREE_ID, HUXLEY_TREE_PATH, type MemberSeed, emptyFamily, huxleyFamily, invitationTokenOf, viewerOf } from '../../test/fixtures';
import { apiErrorResponse } from '../../test/handlers';
import { fakeBackend, mockServer, recordChangeRequests, setUpMockServer } from '../../test/mockServer';
import { type RenderedApp, renderApp } from '../../test/renderApp';

setUpMockServer();

afterEach(() => {
  window.sessionStorage.clear();
  window.localStorage.clear();
  document.documentElement.lang = 'en';
});

const GEORGE_DARWIN: MemberSeed = { memberId: 700, username: 'george', fullName: 'George Darwin', inviterId: null, joinedAt: '2026-12-01T12:00:00Z' };
const CHARLES_GALTON_DARWIN: MemberSeed = { memberId: 701, username: 'charles', fullName: 'Charles Galton Darwin', inviterId: null, joinedAt: '2026-12-02T12:00:00Z' };
const LEONARDS_TOKEN = invitationTokenOf(HUXLEY_INVITATION_IDS.byLeonard);
const LEONARDS_INVITATION = { level: 1, name: 'Leonard Huxley invited you to “The Huxleys”' } as const;
const HUXLEYS_TOWER_PATH = `${HUXLEY_TREE_PATH}/tower/${String(HUXLEY_IDS.thomas)}`;
const TOO_LARGE_TO_SHARE = 'A shared family tree holds at most 2,000 people; this one holds more, so it cannot take new members.';

function seedAndSignIn(member: MemberSeed, ...seeds: FamilySeed[]): void {
  fakeBackend.seed(...seeds);
  fakeBackend.signIn(viewerOf(member));
}

function fiveFamilyTreesOf(member: MemberSeed): FamilySeed[] {
  return Array.from({ length: 5 }, (_, index) => ({ ...emptyFamily(), treeId: 90 + index, name: `The Darwins ${String(index + 1)}`, members: [member] }));
}

function storedJoinToken(): string | null {
  return window.sessionStorage.getItem(JOIN_TOKEN_KEY);
}

function useLeonardsLinkAsCharlesFirst(): void {
  fakeBackend.signIn(viewerOf(CHARLES_GALTON_DARWIN));
  fakeBackend.acceptInvitation(LEONARDS_TOKEN);
  fakeBackend.signIn(viewerOf(GEORGE_DARWIN));
}

function recordAddressesAtLookup(renderedAppHolder: { current?: RenderedApp }): string[] {
  const addresses: string[] = [];
  function record({ request }: { request: Request }): void {
    if (new URL(request.url).pathname === '/api/invitations/lookup/') {
      addresses.push(renderedAppHolder.current?.router.state.location.pathname ?? 'before the app rendered');
    }
  }
  mockServer.events.on('request:start', record);
  onTestFinished(() => {
    mockServer.events.removeListener('request:start', record);
  });
  return addresses;
}

test('a relative who opens the link sees who invites them to which tree, joins it, and lands in it', async () => {
  seedAndSignIn(GEORGE_DARWIN, huxleyFamily());
  const { router, user } = renderApp(joinPath(LEONARDS_TOKEN));
  expect(await screen.findByRole('heading', LEONARDS_INVITATION)).toBeInTheDocument();
  expect(screen.getByText('2 people')).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Join' }));
  await waitFor(() => {
    expect(router.state.location.pathname).toBe(HUXLEYS_TOWER_PATH);
  });
  expect(await screen.findByRole('link', { name: 'The Huxleys' })).toHaveAttribute('href', '/trees');
  expect(fakeBackend.getTree(HUXLEY_TREE_ID).sharing.findMembershipOf(viewerOf(GEORGE_DARWIN))?.inviterId).toBe(HUXLEY_MEMBERS.leonard.memberId);
  expect(storedJoinToken()).toBeNull();
  fakeBackend.signIn(viewerOf(CHARLES_GALTON_DARWIN));
  expect(fakeBackend.findInvitationRefusal(LEONARDS_TOKEN)?.code).toBe('tree_invitation.used');
});

test.each([
  { state: 'open', invitationId: HUXLEY_INVITATION_IDS.byLeonard },
  { state: 'used', invitationId: HUXLEY_INVITATION_IDS.usedByLeonard },
  { state: 'expired', invitationId: HUXLEY_INVITATION_IDS.expiredByLeonard },
])('a member who opens a link to their own tree that is $state is offered the tree, joins nothing, and the tab forgets the link', async ({ invitationId }) => {
  seedAndSignIn(HUXLEY_MEMBERS.julian, huxleyFamily());
  const changeRequests = recordChangeRequests();
  renderApp(joinPath(invitationTokenOf(invitationId)));
  expect(await screen.findByRole('heading', LEONARDS_INVITATION)).toBeInTheDocument();
  expect(screen.getByText('You are already a member of this family tree.')).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Open the tree' })).toHaveAttribute('href', HUXLEY_TREE_PATH);
  expect(screen.queryByRole('button', { name: 'Join' })).not.toBeInTheDocument();
  await waitFor(() => {
    expect(storedJoinToken()).toBeNull();
  });
  expect(changeRequests).toEqual(['POST /api/invitations/lookup/']);
});

test.each([
  { situation: 'not valid', token: invitationTokenOf(999), text: 'This invitation link is not valid. Ask for a new one.' },
  { situation: 'used', token: invitationTokenOf(HUXLEY_INVITATION_IDS.usedByLeonard), text: 'This invitation link has been used already. Ask for a new one.' },
  { situation: 'expired', token: invitationTokenOf(HUXLEY_INVITATION_IDS.expiredByLeonard), text: 'This invitation link has expired. Ask for a new one.' },
])('a link that is $situation says so and offers no Join, and the tab forgets it', async ({ token, text }) => {
  seedAndSignIn(GEORGE_DARWIN, huxleyFamily());
  renderApp(joinPath(token));
  expect(await screen.findByText(text)).toBeInTheDocument();
  expect(screen.getByRole('heading', { level: 1, name: 'Join a family tree' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Join' })).not.toBeInTheDocument();
  await waitFor(() => {
    expect(storedJoinToken()).toBeNull();
  });
  cleanup();
  renderApp(JOIN_PATH);
  expect(await screen.findByText('Open the invitation link again.')).toBeInTheDocument();
});

test('a refusal stays on the page when the language changes, in the new language', async () => {
  seedAndSignIn(GEORGE_DARWIN, huxleyFamily());
  const { user } = renderApp(joinPath(invitationTokenOf(HUXLEY_INVITATION_IDS.usedByLeonard)));
  expect(await screen.findByText('This invitation link has been used already. Ask for a new one.')).toBeInTheDocument();
  await waitFor(() => {
    expect(storedJoinToken()).toBeNull();
  });
  await user.click(screen.getByRole('button', { name: 'Русский' }));
  expect(await screen.findByText('Эта ссылка-приглашение уже использована. Попросите новую.')).toBeInTheDocument();
});

test('a cancelled link says it is not valid', async () => {
  seedAndSignIn(GEORGE_DARWIN, huxleyFamily());
  fakeBackend.getTree(HUXLEY_TREE_ID).sharing.cancelInvitation(HUXLEY_INVITATION_IDS.byLeonard);
  renderApp(joinPath(LEONARDS_TOKEN));
  expect(await screen.findByText('This invitation link is not valid. Ask for a new one.')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Join' })).not.toBeInTheDocument();
});

test('a guest keeps the link while they sign in with their own account, and then sees the invitation', async () => {
  fakeBackend.seed(huxleyFamily());
  renderApp(joinPath(LEONARDS_TOKEN));
  expect(await screen.findByText('Sign in with your own account to join a family tree.')).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Sign in with another account' })).toHaveAttribute('href', '/oauth2/sign_out?rd=/join');
  expect(screen.queryByRole('button', { name: 'Join' })).not.toBeInTheDocument();
  expect(storedJoinToken()).toBe(LEONARDS_TOKEN);
  cleanup();
  fakeBackend.signIn(viewerOf(GEORGE_DARWIN));
  renderApp(JOIN_PATH);
  expect(await screen.findByRole('heading', LEONARDS_INVITATION)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Join' })).toBeInTheDocument();
});

test.each([
  { situation: 'is in 5 family trees already', seeds: () => [huxleyFamily(), ...fiveFamilyTreesOf(GEORGE_DARWIN)], text: 'Leave one family tree to join a new one.' },
  { situation: 'is invited to a tree too large to share', seeds: () => [{ ...huxleyFamily(), isTooLargeToShare: true }], text: TOO_LARGE_TO_SHARE },
])('a member who $situation sees why instead of Join, and the tab forgets the link', async ({ seeds, text }) => {
  seedAndSignIn(GEORGE_DARWIN, ...seeds());
  renderApp(joinPath(LEONARDS_TOKEN));
  expect(await screen.findByRole('heading', LEONARDS_INVITATION)).toBeInTheDocument();
  expect(screen.getByText(text)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Join' })).not.toBeInTheDocument();
  await waitFor(() => {
    expect(storedJoinToken()).toBeNull();
  });
});

test.each([
  { situation: 'someone else used the link first', changeMeanwhile: useLeonardsLinkAsCharlesFirst, text: 'This invitation link has been used already. Ask for a new one.' },
  { situation: 'the member reached 5 family trees first', changeMeanwhile: () => { seedAndSignIn(GEORGE_DARWIN, huxleyFamily(), ...fiveFamilyTreesOf(GEORGE_DARWIN)); }, text: 'Leave one family tree to join a new one.' },
])('a join refused because $situation says why, offers no Join, and the tab forgets the link', async ({ changeMeanwhile, text }) => {
  seedAndSignIn(GEORGE_DARWIN, huxleyFamily());
  const { user } = renderApp(joinPath(LEONARDS_TOKEN));
  const joinButton = await screen.findByRole('button', { name: 'Join' });
  changeMeanwhile();
  await user.click(joinButton);
  expect(await screen.findByText(text)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Join' })).not.toBeInTheDocument();
  await waitFor(() => {
    expect(storedJoinToken()).toBeNull();
  });
});

test('a join is sent once however often Join is pressed while it runs', async () => {
  seedAndSignIn(GEORGE_DARWIN, huxleyFamily());
  let releaseTheAnswer = (): void => undefined;
  const heldAnswer = new Promise<void>((resolve) => {
    releaseTheAnswer = resolve;
  });
  mockServer.use(
    http.post('/api/invitations/acceptance/', async () => {
      await heldAnswer;
      return HttpResponse.json(fakeBackend.acceptInvitation(LEONARDS_TOKEN));
    }),
  );
  const changeRequests = recordChangeRequests();
  const { router, user } = renderApp(joinPath(LEONARDS_TOKEN));
  await user.click(await screen.findByRole('button', { name: 'Join' }));
  await user.click(await screen.findByRole('button', { name: 'Joining…' }));
  releaseTheAnswer();
  await waitFor(() => {
    expect(router.state.location.pathname).toBe(HUXLEYS_TOWER_PATH);
  });
  expect(changeRequests).toEqual(['POST /api/invitations/lookup/', 'POST /api/invitations/acceptance/']);
});

test('a join that fails says so, the tab forgets the link, and Join again joins', async () => {
  seedAndSignIn(GEORGE_DARWIN, huxleyFamily());
  mockServer.use(http.post('/api/invitations/acceptance/', () => apiErrorResponse(500, { code: 'server.error', message: 'The server failed.' }), { once: true }));
  const { router, user } = renderApp(joinPath(LEONARDS_TOKEN));
  await user.click(await screen.findByRole('button', { name: 'Join' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Something went wrong on our side; try again.');
  await waitFor(() => {
    expect(storedJoinToken()).toBeNull();
  });
  await user.click(screen.getByRole('button', { name: 'Join' }));
  await waitFor(() => {
    expect(router.state.location.pathname).toBe(HUXLEYS_TOWER_PATH);
  });
});

test('an invitation that fails to open can be retried, and the tab forgets the link', async () => {
  seedAndSignIn(GEORGE_DARWIN, huxleyFamily());
  mockServer.use(http.post('/api/invitations/lookup/', () => apiErrorResponse(500, { code: 'server.error', message: 'The server failed.' }), { once: true }));
  const { user } = renderApp(joinPath(LEONARDS_TOKEN));
  const tryAgain = await screen.findByRole('button', { name: 'Try again' });
  await waitFor(() => {
    expect(storedJoinToken()).toBeNull();
  });
  await user.click(tryAgain);
  expect(await screen.findByRole('heading', LEONARDS_INVITATION)).toBeInTheDocument();
});

test('the address loses the token before the page asks about the invitation, in place of the link', async () => {
  seedAndSignIn(GEORGE_DARWIN, huxleyFamily());
  const renderedAppHolder: { current?: RenderedApp } = {};
  const addressesAtLookup = recordAddressesAtLookup(renderedAppHolder);
  renderedAppHolder.current = renderApp(joinPath(LEONARDS_TOKEN));
  const { router } = renderedAppHolder.current;
  expect(await screen.findByRole('heading', LEONARDS_INVITATION)).toBeInTheDocument();
  expect(addressesAtLookup).toEqual([JOIN_PATH]);
  expect(router.state.location.pathname).toBe(JOIN_PATH);
  expect(router.state.historyAction).toBe('REPLACE');
});

test('a reload before Join shows the invitation again', async () => {
  seedAndSignIn(GEORGE_DARWIN, huxleyFamily());
  renderApp(joinPath(LEONARDS_TOKEN));
  await screen.findByRole('heading', LEONARDS_INVITATION);
  cleanup();
  renderApp(JOIN_PATH);
  expect(await screen.findByRole('heading', LEONARDS_INVITATION)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Join' })).toBeInTheDocument();
});

test('an ended session keeps the link, and signing in again comes back to the invitation', async () => {
  seedAndSignIn(GEORGE_DARWIN, huxleyFamily());
  mockServer.use(http.post('/api/invitations/lookup/', () => apiErrorResponse(401, { code: 'auth.unauthenticated', message: 'Your session has ended; sign in again.' }), { once: true }));
  renderApp(joinPath(LEONARDS_TOKEN));
  expect(await screen.findByRole('heading', { level: 1, name: 'Your session has ended' })).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Sign in again' })).toHaveAttribute('href', JOIN_PATH);
  expect(storedJoinToken()).toBe(LEONARDS_TOKEN);
  cleanup();
  renderApp(JOIN_PATH);
  expect(await screen.findByRole('heading', LEONARDS_INVITATION)).toBeInTheDocument();
});

test('a tab that holds no invitation link asks to open it again', async () => {
  renderApp(JOIN_PATH);
  expect(await screen.findByRole('heading', { level: 1, name: 'Join a family tree' })).toBeInTheDocument();
  expect(screen.getByText('Open the invitation link again.')).toBeInTheDocument();
});

test('a browser that refuses storage asks to open the link again instead of failing', async () => {
  seedAndSignIn(GEORGE_DARWIN, huxleyFamily());
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
    throw new DOMException('Storage is blocked.', 'SecurityError');
  });
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
    throw new DOMException('Storage is blocked.', 'SecurityError');
  });
  renderApp(joinPath(LEONARDS_TOKEN));
  expect(await screen.findByText('Open the invitation link again.')).toBeInTheDocument();
});
