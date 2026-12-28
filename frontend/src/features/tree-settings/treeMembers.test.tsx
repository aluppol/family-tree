import { screen, waitFor, within } from '@testing-library/react';
import { http } from 'msw';
import { expect, test } from 'vitest';
import { FRANCIS_GALTON, HUXLEY_MEMBERS, HUXLEY_TREE_PATH, type MemberSeed, emptyFamily, huxleyFamily, viewerOf } from '../../test/fixtures';
import { apiErrorResponse } from '../../test/handlers';
import { fakeBackend, mockServer, setUpMockServer } from '../../test/mockServer';
import { renderApp } from '../../test/renderApp';

setUpMockServer();

function seedTheHuxleysFor(member: MemberSeed): void {
  fakeBackend.seed(huxleyFamily());
  fakeBackend.signIn(viewerOf(member));
}

function invitedRelative(index: number): MemberSeed {
  return { memberId: 700 + index, username: `relative${String(index)}`, fullName: `Relative ${String(index).padStart(2, '0')}`, inviterId: FRANCIS_GALTON.memberId, joinedAt: `2026-12-${String(1 + (index % 28)).padStart(2, '0')}T12:00:00Z` };
}

function textOf(element: HTMLElement): string {
  return element.textContent.replace(/\s+/gu, ' ').trim();
}

async function findMembersSection(): Promise<HTMLElement> {
  const members = await screen.findByRole('region', { name: 'Members' });
  await within(members).findByRole('list');
  return members;
}

test('the members are listed in the order they joined, each with the day they joined, and the viewer is marked', async () => {
  seedTheHuxleysFor(HUXLEY_MEMBERS.julian);
  renderApp(`${HUXLEY_TREE_PATH}/settings`);
  const rows = within(within(await findMembersSection()).getByRole('list')).getAllByRole('listitem');
  expect(rows.map(textOf)).toEqual([
    'Leonard Huxley Joined 2 Nov 2026',
    'Unnamed member Joined 9 Nov 2026',
    'Julian Huxley You Joined 16 Nov 2026',
    'Aldous Huxley Joined 23 Nov 2026 Remove Aldous Huxley',
    'Francis Galton Joined 30 Nov 2026 Remove Francis Galton',
  ]);
});

test.each([
  { member: HUXLEY_MEMBERS.leonard, removableNames: ['Unnamed member', 'Julian Huxley', 'Aldous Huxley', 'Francis Galton'] },
  { member: HUXLEY_MEMBERS.julian, removableNames: ['Aldous Huxley', 'Francis Galton'] },
  { member: HUXLEY_MEMBERS.francis, removableNames: [] },
])('$member.fullName is offered Remove only on the members below them in the invite chain', async ({ member, removableNames }) => {
  seedTheHuxleysFor(member);
  renderApp(`${HUXLEY_TREE_PATH}/settings`);
  const members = await findMembersSection();
  expect(within(members).getByText('Leonard Huxley')).toBeInTheDocument();
  const removeButtons = within(members).queryAllByRole('button', { name: /^Remove / });
  expect(removeButtons.map((removeButton) => textOf(removeButton).replace(/^Remove /u, ''))).toEqual(removableNames);
});

test('a removed member and their links are gone, and the people they invited stay', async () => {
  seedTheHuxleysFor(HUXLEY_MEMBERS.leonard);
  const { user } = renderApp(`${HUXLEY_TREE_PATH}/settings`);
  await user.click(await screen.findByRole('button', { name: 'Remove Julian Huxley' }));
  const dialog = screen.getByRole('dialog', { name: 'Remove Julian Huxley?' });
  expect(dialog).toHaveTextContent('Remove Julian Huxley from “The Huxleys”? They lose the family tree, and their open invitation links stop working. The people they invited stay.');
  await user.click(within(dialog).getByRole('button', { name: 'Remove from the tree' }));
  const members = screen.getByRole('region', { name: 'Members' });
  await waitFor(() => {
    expect(within(members).queryByText('Julian Huxley')).not.toBeInTheDocument();
  });
  expect(within(members).getByRole('button', { name: 'Remove Aldous Huxley' })).toBeInTheDocument();
  expect(within(members).getByRole('button', { name: 'Remove Francis Galton' })).toBeInTheDocument();
  const invitations = screen.getByRole('region', { name: 'Invitation links' });
  expect(within(invitations).getByText('Made by Leonard Huxley')).toBeInTheDocument();
  expect(within(invitations).queryByText('Made by Julian Huxley')).not.toBeInTheDocument();
});

test('more members load a page at a time', async () => {
  fakeBackend.seed({ ...emptyFamily(), members: [FRANCIS_GALTON, ...Array.from({ length: 50 }, (_, index) => invitedRelative(index + 1))] });
  fakeBackend.signIn(viewerOf(FRANCIS_GALTON));
  const { user } = renderApp('/trees/40/settings');
  const list = within(await findMembersSection()).getByRole('list');
  expect(within(list).getAllByRole('listitem')).toHaveLength(50);
  await user.click(screen.getByRole('button', { name: 'Load more members' }));
  await waitFor(() => {
    expect(within(list).getAllByRole('listitem')).toHaveLength(51);
  });
  expect(screen.queryByRole('button', { name: 'Load more members' })).not.toBeInTheDocument();
});

test('a members list that fails to load can be retried', async () => {
  seedTheHuxleysFor(HUXLEY_MEMBERS.julian);
  mockServer.use(http.get('/api/trees/:treeId/members/', () => apiErrorResponse(500, { code: 'server.error', message: 'The server failed.' }), { once: true }));
  const { user } = renderApp(`${HUXLEY_TREE_PATH}/settings`);
  const members = await screen.findByRole('region', { name: 'Members' });
  await user.click(await within(members).findByRole('button', { name: 'Try again' }));
  expect(await within(members).findByText('Leonard Huxley')).toBeInTheDocument();
});
