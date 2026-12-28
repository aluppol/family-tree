import { act, screen, waitFor, within } from '@testing-library/react';
import { http } from 'msw';
import { expect, test } from 'vitest';
import { type FamilySeed, MEMBER_VIEWER, darwinFamily, emptyFamily, huxleyFamily } from '../../test/fixtures';
import { apiErrorResponse } from '../../test/handlers';
import { fakeBackend, mockServer, setUpMockServer } from '../../test/mockServer';
import { renderApp } from '../../test/renderApp';

setUpMockServer();

const NAME_FIELD = { name: 'Family tree name' };

function numberedFamily(index: number): FamilySeed {
  return { ...emptyFamily(), treeId: 100 + index, name: `Family ${String(index).padStart(2, '0')}` };
}

test("each of a member's family trees has a card with its name, people count and first members, ordered by name", async () => {
  fakeBackend.seed(huxleyFamily(), darwinFamily(), { ...emptyFamily(), treeId: 70 });
  fakeBackend.signIn(MEMBER_VIEWER);
  renderApp('/trees');
  const cards = within(await screen.findByRole('list', { name: 'Your family trees' })).getAllByRole('link');
  expect(cards.map((card) => card.getAttribute('href'))).toEqual(['/trees/70', '/trees/60']);
  expect(cards[0]).toHaveTextContent('Family tree');
  expect(cards[0]).toHaveTextContent('0 people');
  expect(cards[0]).toHaveTextContent('Francis Galton');
  expect(cards[1]).toHaveTextContent('The Huxleys');
  expect(cards[1]).toHaveTextContent('2 people');
  expect(cards[1]).toHaveTextContent('Leonard Huxley, Unnamed member, Julian Huxley and 2 more');
});

test('a guest is listed the sandbox alone, and its card names no members', async () => {
  fakeBackend.seed(darwinFamily(), huxleyFamily());
  renderApp('/trees');
  const cards = within(await screen.findByRole('list', { name: 'Your family trees' })).getAllByRole('link');
  expect(cards).toHaveLength(1);
  expect(cards[0]).toHaveTextContent(/^The Darwins 5 people$/u);
});

test('more family trees load a page at a time', async () => {
  fakeBackend.seed(...Array.from({ length: 51 }, (_, index) => numberedFamily(index + 1)));
  fakeBackend.signIn(MEMBER_VIEWER);
  const { user } = renderApp('/trees');
  const list = await screen.findByRole('list', { name: 'Your family trees' });
  expect(within(list).getAllByRole('link')).toHaveLength(50);
  await user.click(screen.getByRole('button', { name: 'Load more' }));
  expect(await within(list).findByRole('link', { name: /Family 51/ })).toHaveAttribute('href', '/trees/151');
  expect(screen.queryByRole('button', { name: 'Load more' })).not.toBeInTheDocument();
});

test('New family tree starts a tree that opens empty', async () => {
  fakeBackend.seed(huxleyFamily());
  fakeBackend.signIn(MEMBER_VIEWER);
  const { router, user } = renderApp('/trees');
  await user.click(await screen.findByRole('button', { name: 'New family tree' }));
  const dialog = screen.getByRole('dialog', { name: 'New family tree' });
  await user.type(within(dialog).getByRole('textbox', NAME_FIELD), 'The Galtons');
  await user.click(within(dialog).getByRole('button', { name: 'Start the family tree' }));
  expect(await screen.findByRole('heading', { level: 1, name: 'Start your family tree' })).toBeInTheDocument();
  expect(router.state.location.pathname).toMatch(/^\/trees\/\d+$/u);
  expect(screen.getByRole('link', { name: 'The Galtons' })).toHaveAttribute('href', '/trees');
});

test('a family tree started a moment ago is on the family trees page', async () => {
  fakeBackend.seed(huxleyFamily());
  fakeBackend.signIn(MEMBER_VIEWER);
  const { router, user } = renderApp('/trees');
  await user.click(await screen.findByRole('button', { name: 'New family tree' }));
  await user.type(within(screen.getByRole('dialog', { name: 'New family tree' })).getByRole('textbox', NAME_FIELD), 'The Galtons');
  await user.click(screen.getByRole('button', { name: 'Start the family tree' }));
  await screen.findByRole('heading', { level: 1, name: 'Start your family tree' });
  await act(() => router.navigate('/trees'));
  expect(await screen.findByRole('link', { name: /The Galtons/ })).toHaveTextContent('Francis Galton');
  expect(screen.getByRole('link', { name: /The Huxleys/ })).toBeInTheDocument();
});

test('a member in five family trees is told to leave one instead of being asked for a name', async () => {
  fakeBackend.seed(...[1, 2, 3, 4, 5].map(numberedFamily));
  fakeBackend.signIn(MEMBER_VIEWER);
  const { user } = renderApp('/trees');
  await user.click(await screen.findByRole('button', { name: 'New family tree' }));
  const dialog = screen.getByRole('dialog', { name: 'New family tree' });
  expect(within(dialog).getByText('Leave one family tree to start a new one.')).toBeInTheDocument();
  expect(within(dialog).queryByRole('textbox', NAME_FIELD)).not.toBeInTheDocument();
});

test('a start the server refuses after the page loaded says why in the dialog', async () => {
  fakeBackend.seed(...[1, 2, 3, 4].map(numberedFamily));
  fakeBackend.signIn(MEMBER_VIEWER);
  const { router, user } = renderApp('/trees');
  await user.click(await screen.findByRole('button', { name: 'New family tree' }));
  const dialog = screen.getByRole('dialog', { name: 'New family tree' });
  fakeBackend.startFamilyTree('The Wedgwoods');
  await user.type(within(dialog).getByRole('textbox', NAME_FIELD), 'The Galtons');
  await user.click(within(dialog).getByRole('button', { name: 'Start the family tree' }));
  expect(await within(dialog).findByRole('alert')).toHaveTextContent('Leave one family tree to start a new one.');
  expect(within(dialog).getByRole('textbox', NAME_FIELD)).not.toHaveAttribute('aria-invalid', 'true');
  expect(router.state.location.pathname).toBe('/trees');
});

test('a guest is told that a new family tree needs an own account', async () => {
  const { user } = renderApp('/trees');
  await user.click(await screen.findByRole('button', { name: 'New family tree' }));
  const dialog = screen.getByRole('dialog', { name: 'New family tree' });
  expect(within(dialog).getByText('Sharing and more family trees need your own account.')).toBeInTheDocument();
  expect(within(dialog).queryByRole('textbox', NAME_FIELD)).not.toBeInTheDocument();
});

test('without any family tree the page points to New family tree and to invite links', async () => {
  fakeBackend.seed();
  fakeBackend.signIn(MEMBER_VIEWER);
  renderApp('/trees');
  expect(await screen.findByRole('heading', { level: 2, name: 'No family trees yet' })).toBeInTheDocument();
  expect(screen.getByText('Got an invite link from a relative? Open it to join their tree.')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'New family tree' })).toBeInTheDocument();
});

test('closing the start dialog leaves the family trees page as it was', async () => {
  fakeBackend.seed(huxleyFamily());
  fakeBackend.signIn(MEMBER_VIEWER);
  const { router, user } = renderApp('/trees');
  await user.click(await screen.findByRole('button', { name: 'New family tree' }));
  await user.click(within(screen.getByRole('dialog', { name: 'New family tree' })).getByRole('button', { name: 'Cancel' }));
  await waitFor(() => {
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
  expect(router.state.location.pathname).toBe('/trees');
  expect(screen.getByRole('link', { name: /The Huxleys/ })).toBeInTheDocument();
});

test('a failed family trees list can be retried', async () => {
  mockServer.use(http.get('/api/trees/', () => apiErrorResponse(500, { code: 'server.error', message: 'The server failed.' })));
  const { user } = renderApp('/trees');
  expect(await screen.findByRole('heading', { name: 'Cannot reach the server' })).toBeInTheDocument();
  mockServer.resetHandlers();
  await user.click(screen.getByRole('button', { name: 'Try again' }));
  expect(await screen.findByRole('link', { name: /The Darwins/ })).toHaveAttribute('href', '/trees/40');
});
