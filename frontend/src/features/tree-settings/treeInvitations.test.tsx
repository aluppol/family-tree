import { screen, waitFor, within } from '@testing-library/react';
import { HttpResponse, http } from 'msw';
import { expect, onTestFinished, test, vi } from 'vitest';
import type { NewTreeInvitation } from '../../api/types';
import { FRANCIS_GALTON, HUXLEY_INVITATION_IDS, HUXLEY_MEMBERS, HUXLEY_TREE_ID, HUXLEY_TREE_PATH, type InvitationSeed, type MemberSeed, emptyFamily, huxleyFamily, viewerOf } from '../../test/fixtures';
import { apiErrorResponse } from '../../test/handlers';
import { fakeBackend, mockServer, recordChangeRequests, setUpMockServer } from '../../test/mockServer';
import { renderApp } from '../../test/renderApp';

setUpMockServer();

const TOO_LARGE_TO_SHARE = 'A shared family tree holds at most 2,000 people; this one holds more, so it cannot take new members.';

function seedTheHuxleysFor(member: MemberSeed): void {
  fakeBackend.seed(huxleyFamily());
  fakeBackend.signIn(viewerOf(member));
}

function invitationOfFrancis(index: number): InvitationSeed {
  return { invitationId: 800 + index, inviterId: FRANCIS_GALTON.memberId, expiresAt: `2027-01-11T12:${String(index).padStart(2, '0')}:00Z`, acceptedAt: null };
}

function textOf(element: HTMLElement): string {
  return element.textContent.replace(/\s+/gu, ' ').trim();
}

async function findInvitationRows(): Promise<HTMLElement[]> {
  const invitations = await screen.findByRole('region', { name: 'Invitation links' });
  return within(await within(invitations).findByRole('list')).getAllByRole('listitem');
}

async function makeALinkInTheInviteDialog(user: ReturnType<typeof renderApp>['user']): Promise<HTMLElement> {
  await user.click(await screen.findByRole('button', { name: 'Invite a relative' }));
  const dialog = screen.getByRole('dialog', { name: 'Invite a relative' });
  await user.click(within(dialog).getByRole('button', { name: 'Make the link' }));
  await within(dialog).findByRole('textbox', { name: 'Invitation link' });
  return dialog;
}

test('the open links are listed newest first with who made them and until when they work', async () => {
  seedTheHuxleysFor(HUXLEY_MEMBERS.julian);
  renderApp(`${HUXLEY_TREE_PATH}/settings`);
  const rows = await findInvitationRows();
  expect(rows.map(textOf)).toEqual([
    'Made by Aldous Huxley Works until 11 Jan 2027 Cancel link Aldous Huxley',
    'Made by Julian Huxley Works until 10 Jan 2027 Cancel link Julian Huxley',
    'Made by Unnamed member Works until 9 Jan 2027',
    'Made by Leonard Huxley Works until 8 Jan 2027',
  ]);
});

test.each([
  { member: HUXLEY_MEMBERS.leonard, cancellableInviters: ['Aldous Huxley', 'Julian Huxley', 'Unnamed member', 'Leonard Huxley'] },
  { member: HUXLEY_MEMBERS.julian, cancellableInviters: ['Aldous Huxley', 'Julian Huxley'] },
  { member: HUXLEY_MEMBERS.francis, cancellableInviters: [] },
])('$member.fullName is offered Cancel only on their own links and those of the members below them', async ({ member, cancellableInviters }) => {
  seedTheHuxleysFor(member);
  renderApp(`${HUXLEY_TREE_PATH}/settings`);
  const rows = await findInvitationRows();
  expect(rows).toHaveLength(4);
  const cancelButtons = within(screen.getByRole('region', { name: 'Invitation links' })).queryAllByRole('button', { name: /^Cancel link / });
  expect(cancelButtons.map((cancelButton) => textOf(cancelButton).replace(/^Cancel link /u, ''))).toEqual(cancellableInviters);
});

test('a cancelled link is gone from the list', async () => {
  seedTheHuxleysFor(HUXLEY_MEMBERS.julian);
  const { user } = renderApp(`${HUXLEY_TREE_PATH}/settings`);
  await user.click(await screen.findByRole('button', { name: 'Cancel link Julian Huxley' }));
  const dialog = screen.getByRole('dialog', { name: 'Cancel this invitation link?' });
  expect(dialog).toHaveTextContent('The link Julian Huxley made stops working, and nobody can join with it any more.');
  await user.click(within(dialog).getByRole('button', { name: 'Cancel the link' }));
  const invitations = screen.getByRole('region', { name: 'Invitation links' });
  await waitFor(() => {
    expect(within(invitations).queryByText('Made by Julian Huxley')).not.toBeInTheDocument();
  });
  expect(within(invitations).getByText('Made by Aldous Huxley')).toBeInTheDocument();
  expect(fakeBackend.getTree(HUXLEY_TREE_ID).sharing.findCancellingRefusal(HUXLEY_MEMBERS.julian.memberId, HUXLEY_INVITATION_IDS.byJulian)?.code).toBe('tree_invitation.not_found');
});

test('inviting a relative makes a link for one person, copies it, and lists it first', async () => {
  seedTheHuxleysFor(HUXLEY_MEMBERS.julian);
  const inviteRelative = vi.spyOn(fakeBackend.getTree(HUXLEY_TREE_ID).sharing, 'inviteRelative');
  const { user } = renderApp(`${HUXLEY_TREE_PATH}/settings`);
  await user.click(await screen.findByRole('button', { name: 'Invite a relative' }));
  const dialog = screen.getByRole('dialog', { name: 'Invite a relative' });
  expect(dialog).toHaveTextContent('Make a link for one relative. It lets one person join “The Huxleys” within 7 days.');
  await user.click(within(dialog).getByRole('button', { name: 'Make the link' }));
  await within(dialog).findByRole('textbox', { name: 'Invitation link' });
  const newTreeInvitation = inviteRelative.mock.results[0]?.value as NewTreeInvitation;
  const link = `${window.location.origin}/join/${newTreeInvitation.token}`;
  expect(within(dialog).getByRole('textbox', { name: 'Invitation link' })).toHaveValue(link);
  expect(dialog).toHaveTextContent('The link works until 12 Jan 2027.');
  expect(within(dialog).queryByRole('button', { name: 'Share' })).not.toBeInTheDocument();
  await user.click(within(dialog).getByRole('button', { name: 'Copy link' }));
  expect(await within(dialog).findByText('The link is copied.')).toBeInTheDocument();
  await expect(navigator.clipboard.readText()).resolves.toBe(link);
  await user.click(within(dialog).getByRole('button', { name: 'Close' }));
  const list = within(screen.getByRole('region', { name: 'Invitation links' })).getByRole('list');
  await waitFor(() => {
    expect(within(list).getAllByRole('listitem').map(textOf)[0]).toBe('Made by Julian Huxley Works until 12 Jan 2027 Cancel link Julian Huxley');
  });
});

test('Share hands the link to the browser where it can share', async () => {
  seedTheHuxleysFor(HUXLEY_MEMBERS.julian);
  const share = vi.fn(() => Promise.resolve());
  Object.defineProperty(navigator, 'share', { configurable: true, value: share });
  onTestFinished(() => {
    Reflect.deleteProperty(navigator, 'share');
  });
  const { user } = renderApp(`${HUXLEY_TREE_PATH}/settings`);
  const dialog = await makeALinkInTheInviteDialog(user);
  const link = within(dialog).getByRole('textbox', { name: 'Invitation link' });
  await user.click(within(dialog).getByRole('button', { name: 'Share' }));
  expect(share).toHaveBeenCalledWith({ title: 'The Huxleys', url: (link as HTMLInputElement).value });
});

test('a link the browser does not copy says so', async () => {
  seedTheHuxleysFor(HUXLEY_MEMBERS.julian);
  const { user } = renderApp(`${HUXLEY_TREE_PATH}/settings`);
  const dialog = await makeALinkInTheInviteDialog(user);
  vi.spyOn(navigator.clipboard, 'writeText').mockRejectedValue(new DOMException('Denied', 'NotAllowedError'));
  await user.click(within(dialog).getByRole('button', { name: 'Copy link' }));
  expect(await within(dialog).findByRole('alert')).toHaveTextContent('Your browser did not copy the link. Select it and copy it yourself.');
  expect(within(dialog).queryByText('The link is copied.')).not.toBeInTheDocument();
});

test('a link the server refuses to make says why in the dialog, and asking again makes it', async () => {
  seedTheHuxleysFor(HUXLEY_MEMBERS.julian);
  mockServer.use(http.post('/api/trees/:treeId/invitations/', () => apiErrorResponse(400, { code: 'family_tree.too_large_to_share', message: TOO_LARGE_TO_SHARE }), { once: true }));
  const { user } = renderApp(`${HUXLEY_TREE_PATH}/settings`);
  await user.click(await screen.findByRole('button', { name: 'Invite a relative' }));
  const dialog = screen.getByRole('dialog', { name: 'Invite a relative' });
  await user.click(within(dialog).getByRole('button', { name: 'Make the link' }));
  expect(await within(dialog).findByRole('alert')).toHaveTextContent(TOO_LARGE_TO_SHARE);
  await user.click(within(dialog).getByRole('button', { name: 'Make the link' }));
  expect(await within(dialog).findByRole('textbox', { name: 'Invitation link' })).toBeInTheDocument();
});

test('a link is made with one request however often Make the link is pressed while it is being made', async () => {
  seedTheHuxleysFor(HUXLEY_MEMBERS.julian);
  let releaseTheAnswer = (): void => undefined;
  const heldAnswer = new Promise<void>((resolve) => {
    releaseTheAnswer = resolve;
  });
  mockServer.use(
    http.post('/api/trees/:treeId/invitations/', async () => {
      await heldAnswer;
      return HttpResponse.json<NewTreeInvitation>({ id: 900, token: 'held-answer-token-'.padEnd(43, 'x'), expires_at: '2027-01-12T12:00:00Z' }, { status: 201 });
    }),
  );
  const changeRequests = recordChangeRequests();
  const { user } = renderApp(`${HUXLEY_TREE_PATH}/settings`);
  await user.click(await screen.findByRole('button', { name: 'Invite a relative' }));
  const dialog = screen.getByRole('dialog', { name: 'Invite a relative' });
  await user.click(within(dialog).getByRole('button', { name: 'Make the link' }));
  await user.click(await within(dialog).findByRole('button', { name: 'Making the link…' }));
  releaseTheAnswer();
  expect(await within(dialog).findByRole('textbox', { name: 'Invitation link' })).toBeInTheDocument();
  expect(changeRequests).toEqual(['POST /api/trees/60/invitations/']);
});

test('a family tree too large to share shows the limit instead of Invite', async () => {
  fakeBackend.seed({ ...huxleyFamily(), isTooLargeToShare: true });
  fakeBackend.signIn(viewerOf(HUXLEY_MEMBERS.julian));
  renderApp(`${HUXLEY_TREE_PATH}/settings`);
  const invitations = await screen.findByRole('region', { name: 'Invitation links' });
  expect(await within(invitations).findByText(TOO_LARGE_TO_SHARE)).toBeInTheDocument();
  expect(within(invitations).queryByRole('button', { name: 'Invite a relative' })).not.toBeInTheDocument();
});

test('more links load a page at a time', async () => {
  fakeBackend.seed({ ...emptyFamily(), invitations: Array.from({ length: 51 }, (_, index) => invitationOfFrancis(index + 1)) });
  fakeBackend.signIn(viewerOf(FRANCIS_GALTON));
  const { user } = renderApp('/trees/40/settings');
  const rows = await findInvitationRows();
  expect(rows).toHaveLength(50);
  await user.click(screen.getByRole('button', { name: 'Load more links' }));
  await waitFor(async () => {
    expect(await findInvitationRows()).toHaveLength(51);
  });
  expect(screen.queryByRole('button', { name: 'Load more links' })).not.toBeInTheDocument();
});

test('a links list that fails to load can be retried', async () => {
  seedTheHuxleysFor(HUXLEY_MEMBERS.julian);
  mockServer.use(http.get('/api/trees/:treeId/invitations/', () => apiErrorResponse(500, { code: 'server.error', message: 'The server failed.' }), { once: true }));
  const { user } = renderApp(`${HUXLEY_TREE_PATH}/settings`);
  const invitations = await screen.findByRole('region', { name: 'Invitation links' });
  await user.click(await within(invitations).findByRole('button', { name: 'Try again' }));
  expect(await within(invitations).findByText('Made by Aldous Huxley')).toBeInTheDocument();
});

test('a share the browser refuses or the person cancels leaves the link as it was', async () => {
  seedTheHuxleysFor(HUXLEY_MEMBERS.julian);
  Object.defineProperty(navigator, 'share', { configurable: true, value: () => Promise.reject(new DOMException('Share canceled', 'AbortError')) });
  onTestFinished(() => {
    Reflect.deleteProperty(navigator, 'share');
  });
  const { user } = renderApp(`${HUXLEY_TREE_PATH}/settings`);
  const dialog = await makeALinkInTheInviteDialog(user);
  await user.click(within(dialog).getByRole('button', { name: 'Share' }));
  expect(within(dialog).queryByRole('alert')).not.toBeInTheDocument();
  expect(within(dialog).getByRole('textbox', { name: 'Invitation link' })).toBeInTheDocument();
});
