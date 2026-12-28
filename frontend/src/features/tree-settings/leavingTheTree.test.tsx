import { act, screen, waitFor, within } from '@testing-library/react';
import type { UserEvent } from '@testing-library/user-event';
import { expect, test, vi } from 'vitest';
import { DARWIN_IDS, DARWIN_TREE_ID, DARWIN_TREE_PATH, type FamilySeed, HUXLEY_MEMBERS, HUXLEY_TREE_ID, HUXLEY_TREE_PATH, type MemberSeed, huxleyFamily, memberDarwinFamily, viewerOf } from '../../test/fixtures';
import { fakeBackend, recordChangeRequests, setUpMockServer } from '../../test/mockServer';
import { renderApp } from '../../test/renderApp';

setUpMockServer();

function textOf(element: HTMLElement): string {
  return element.textContent.replace(/\s+/gu, ' ').trim();
}

function seedAndSignIn(member: MemberSeed, ...seeds: FamilySeed[]): void {
  fakeBackend.seed(...seeds);
  fakeBackend.signIn(viewerOf(member));
}

test.each([
  { situation: 'a member who did not start the tree', member: HUXLEY_MEMBERS.francis, seed: huxleyFamily, treePath: HUXLEY_TREE_PATH, actions: ['Leave the family tree'] },
  { situation: 'its creator, with other members in it', member: HUXLEY_MEMBERS.leonard, seed: huxleyFamily, treePath: HUXLEY_TREE_PATH, actions: ['Hand the family tree over'] },
  { situation: 'its creator, alone in it', member: HUXLEY_MEMBERS.francis, seed: memberDarwinFamily, treePath: DARWIN_TREE_PATH, actions: ['Delete the family tree'] },
])('$situation is offered only the way out the server allows', async ({ member, seed, treePath, actions }) => {
  seedAndSignIn(member, seed());
  renderApp(`${treePath}/settings`);
  const leaving = await screen.findByRole('region', { name: 'Leave or delete' });
  expect(within(screen.getByRole('region', { name: 'Members' })).getByRole('list')).toBeInTheDocument();
  expect(within(leaving).getAllByRole('button').map(textOf)).toEqual(actions);
});

const NOTHING_TO_CHOOSE = (): Promise<void> => Promise.resolve();

test.each([
  { wayOut: 'Leave the family tree', confirm: 'Leave', member: HUXLEY_MEMBERS.francis, seed: huxleyFamily, treePath: HUXLEY_TREE_PATH, personLink: /Thomas Henry Huxley/u, prepareConfirm: NOTHING_TO_CHOOSE },
  {
    wayOut: 'Hand the family tree over',
    confirm: 'Hand over and leave',
    member: HUXLEY_MEMBERS.leonard,
    seed: huxleyFamily,
    treePath: HUXLEY_TREE_PATH,
    personLink: /Thomas Henry Huxley/u,
    prepareConfirm: async (dialog: HTMLElement, user: UserEvent): Promise<void> => {
      await user.selectOptions(within(dialog).getByRole('combobox', { name: 'New creator' }), 'Julian Huxley');
    },
  },
  { wayOut: 'Delete the family tree', confirm: 'Delete for good', member: HUXLEY_MEMBERS.francis, seed: memberDarwinFamily, treePath: DARWIN_TREE_PATH, personLink: /Charles Robert Darwin/u, prepareConfirm: NOTHING_TO_CHOOSE },
])('after $wayOut, Back skips the settings, and the page before them no longer shows the tree', async ({ wayOut, confirm, member, seed, treePath, personLink, prepareConfirm }) => {
  seedAndSignIn(member, seed());
  const { router, user } = renderApp(`${treePath}/people`);
  await screen.findByRole('link', { name: personLink });
  await user.click(within(screen.getByRole('navigation', { name: 'Main' })).getByRole('link', { name: 'Tree settings' }));
  await user.click(await screen.findByRole('button', { name: wayOut }));
  const dialog = screen.getByRole('dialog');
  await prepareConfirm(dialog, user);
  await user.click(within(dialog).getByRole('button', { name: confirm }));
  await waitFor(() => {
    expect(router.state.location.pathname).toBe('/trees');
  });
  await act(() => router.navigate(-1));
  expect(router.state.location.pathname).toBe(`${treePath}/people`);
  expect(await screen.findByRole('heading', { name: 'Not found' })).toBeInTheDocument();
  expect(screen.queryByRole('link', { name: personLink })).not.toBeInTheDocument();
});

test('a member who leaves is taken to the family trees page, where the tree is gone', async () => {
  seedAndSignIn(HUXLEY_MEMBERS.francis, memberDarwinFamily(), huxleyFamily());
  const { router, user } = renderApp(`${HUXLEY_TREE_PATH}/settings`);
  await user.click(await screen.findByRole('button', { name: 'Leave the family tree' }));
  const dialog = screen.getByRole('dialog', { name: 'Leave “The Huxleys”?' });
  expect(dialog).toHaveTextContent('The family tree leaves your Family trees page, and your open invitation links stop working. The people you invited pass to your inviter.');
  await user.click(within(dialog).getByRole('button', { name: 'Leave' }));
  await waitFor(() => {
    expect(router.state.location.pathname).toBe('/trees');
  });
  const cards = within(await screen.findByRole('list', { name: 'Your family trees' })).getAllByRole('link');
  expect(cards.map((card) => card.getAttribute('href'))).toEqual([DARWIN_TREE_PATH]);
});

test('after leaving the family tree opened last, the home page opens the one that is left', async () => {
  seedAndSignIn(HUXLEY_MEMBERS.francis, memberDarwinFamily(), huxleyFamily());
  const { router, user } = renderApp(`${HUXLEY_TREE_PATH}/settings`);
  await user.click(await screen.findByRole('button', { name: 'Leave the family tree' }));
  await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Leave' }));
  await screen.findByRole('list', { name: 'Your family trees' });
  await act(() => router.navigate('/'));
  await waitFor(() => {
    expect(router.state.location.pathname).toBe(`${DARWIN_TREE_PATH}/tower/${String(DARWIN_IDS.charles)}`);
  });
});

test('the creator hands the family tree over to the member they pick, and leaves it', async () => {
  seedAndSignIn(HUXLEY_MEMBERS.leonard, huxleyFamily());
  const handOverAndLeave = vi.spyOn(fakeBackend.getTree(HUXLEY_TREE_ID).sharing, 'handOverAndLeave');
  const { router, user } = renderApp(`${HUXLEY_TREE_PATH}/settings`);
  await user.click(await screen.findByRole('button', { name: 'Hand the family tree over' }));
  const dialog = screen.getByRole('dialog', { name: 'Hand “The Huxleys” over?' });
  const newCreator = within(dialog).getByRole('combobox', { name: 'New creator' });
  expect(within(newCreator).getAllByRole('option').map(textOf)).toEqual(['Choose a member', 'Unnamed member', 'Julian Huxley', 'Aldous Huxley', 'Francis Galton']);
  await user.selectOptions(newCreator, 'Aldous Huxley');
  await user.click(within(dialog).getByRole('button', { name: 'Hand over and leave' }));
  await waitFor(() => {
    expect(router.state.location.pathname).toBe('/trees');
  });
  expect(handOverAndLeave).toHaveBeenCalledWith(HUXLEY_MEMBERS.leonard.memberId, HUXLEY_MEMBERS.aldous.memberId);
  expect(await screen.findByRole('heading', { level: 2, name: 'No family trees yet' })).toBeInTheDocument();
});

test('handing over without a pick asks for the member and sends nothing', async () => {
  seedAndSignIn(HUXLEY_MEMBERS.leonard, huxleyFamily());
  const changeRequests = recordChangeRequests();
  const { user } = renderApp(`${HUXLEY_TREE_PATH}/settings`);
  await user.click(await screen.findByRole('button', { name: 'Hand the family tree over' }));
  const dialog = screen.getByRole('dialog', { name: 'Hand “The Huxleys” over?' });
  await user.click(within(dialog).getByRole('button', { name: 'Hand over and leave' }));
  expect(await within(dialog).findByRole('alert')).toHaveTextContent('Pick the member who takes the family tree over.');
  expect(changeRequests).toEqual([]);
});

test('the creator alone deletes the family tree once the dialog has named its people and offered a copy first', async () => {
  seedAndSignIn(HUXLEY_MEMBERS.francis, memberDarwinFamily());
  const { router, user } = renderApp(`${DARWIN_TREE_PATH}/settings`);
  await user.click(await screen.findByRole('button', { name: 'Delete the family tree' }));
  const dialog = screen.getByRole('dialog', { name: 'Delete “The Darwins”?' });
  expect(dialog).toHaveTextContent('“The Darwins” and its 5 people are deleted for good.');
  expect(within(dialog).getByRole('link', { name: 'Download a copy first (GEDZIP, with the photos)' })).toHaveAttribute('href', '/api/trees/40/gedcom/export/?format=gedzip');
  expect(dialog).toHaveTextContent('If the download does not start, wait a minute and try again.');
  await user.click(within(dialog).getByRole('button', { name: 'Delete for good' }));
  await waitFor(() => {
    expect(router.state.location.pathname).toBe('/trees');
  });
  expect(await screen.findByRole('heading', { level: 2, name: 'No family trees yet' })).toBeInTheDocument();
  expect(fakeBackend.findTree(DARWIN_TREE_ID)).toBeUndefined();
});
