import { act, screen, waitFor } from '@testing-library/react';
import { http } from 'msw';
import { expect, test } from 'vitest';
import { DARWIN_IDS, DARWIN_TREE_ID, DARWIN_TREE_PATH, HUXLEY_IDS, HUXLEY_TREE_ID, HUXLEY_TREE_PATH, MEMBER_VIEWER, huxleyFamily, memberDarwinFamily } from '../../test/fixtures';
import { apiErrorResponse } from '../../test/handlers';
import { fakeBackend, mockServer, recordChangeRequests, setUpMockServer } from '../../test/mockServer';
import { renderApp } from '../../test/renderApp';

setUpMockServer();

const CHARLES_TOWER_PATH = `${DARWIN_TREE_PATH}/tower/${String(DARWIN_IDS.charles)}`;
const THOMAS_TOWER_PATH = `${HUXLEY_TREE_PATH}/tower/${String(HUXLEY_IDS.thomas)}`;
const INVITE_HINT = 'Got an invite link from a relative? Open it to join their tree.';
const NAME_FIELD = { name: 'Family tree name' };
const NAME_RULE = "A family tree's name has 1 to 80 characters.";

test('the home page opens the family tree opened last', async () => {
  fakeBackend.seed(memberDarwinFamily(), huxleyFamily());
  fakeBackend.signIn(MEMBER_VIEWER);
  fakeBackend.openFamilyTree(HUXLEY_TREE_ID);
  const { router } = renderApp('/');
  await waitFor(() => {
    expect(router.state.location.pathname).toBe(THOMAS_TOWER_PATH);
  });
});

test('after another family tree was opened, the home page opens that tree', async () => {
  fakeBackend.seed(memberDarwinFamily(), huxleyFamily());
  fakeBackend.signIn(MEMBER_VIEWER);
  fakeBackend.openFamilyTree(DARWIN_TREE_ID);
  const { router } = renderApp('/');
  await waitFor(() => {
    expect(router.state.location.pathname).toBe(CHARLES_TOWER_PATH);
  });
  await act(() => router.navigate(HUXLEY_TREE_PATH));
  await waitFor(() => {
    expect(router.state.location.pathname).toBe(THOMAS_TOWER_PATH);
  });
  await act(() => router.navigate('/'));
  await waitFor(() => {
    expect(router.state.location.pathname).toBe(THOMAS_TOWER_PATH);
  });
});

test('a family tree opened again is the tree the home page opens', async () => {
  fakeBackend.seed(memberDarwinFamily(), huxleyFamily());
  fakeBackend.signIn(MEMBER_VIEWER);
  const { router } = renderApp(DARWIN_TREE_PATH);
  await waitFor(() => {
    expect(router.state.location.pathname).toBe(CHARLES_TOWER_PATH);
  });
  await act(() => router.navigate(HUXLEY_TREE_PATH));
  await waitFor(() => {
    expect(router.state.location.pathname).toBe(THOMAS_TOWER_PATH);
  });
  await act(() => router.navigate(DARWIN_TREE_PATH));
  await waitFor(() => {
    expect(router.state.location.pathname).toBe(CHARLES_TOWER_PATH);
  });
  await act(() => router.navigate('/'));
  await waitFor(() => {
    expect(router.state.location.pathname).toBe(CHARLES_TOWER_PATH);
  });
});

test('with one family tree and none opened yet the home page opens that tree', async () => {
  fakeBackend.seed(huxleyFamily());
  fakeBackend.signIn(MEMBER_VIEWER);
  const { router } = renderApp('/');
  await waitFor(() => {
    expect(router.state.location.pathname).toBe(THOMAS_TOWER_PATH);
  });
});

test('with several family trees and none opened yet the home page goes to the family trees page', async () => {
  fakeBackend.seed(huxleyFamily(), memberDarwinFamily());
  fakeBackend.signIn(MEMBER_VIEWER);
  const { router } = renderApp('/');
  expect(await screen.findByRole('heading', { level: 1, name: 'Family trees' })).toBeInTheDocument();
  expect(router.state.location.pathname).toBe('/trees');
});

test('without any family tree the home page shows the start form', async () => {
  fakeBackend.seed();
  fakeBackend.signIn(MEMBER_VIEWER);
  const { router } = renderApp('/');
  expect(await screen.findByRole('heading', { level: 1, name: 'Start a family tree' })).toBeInTheDocument();
  expect(screen.getByRole('textbox', NAME_FIELD)).toHaveValue('');
  expect(screen.getByText(INVITE_HINT)).toBeInTheDocument();
  expect(router.state.location.pathname).toBe('/');
});

test('a new family tree named on the start form opens empty, with Add person and Import', async () => {
  fakeBackend.seed();
  fakeBackend.signIn(MEMBER_VIEWER);
  const { router, user } = renderApp('/');
  await user.type(await screen.findByRole('textbox', NAME_FIELD), '  The Galtons ');
  await user.click(screen.getByRole('button', { name: 'Start the family tree' }));
  expect(await screen.findByRole('heading', { level: 1, name: 'Start your family tree' })).toBeInTheDocument();
  expect(router.state.location.pathname).toMatch(/^\/trees\/\d+$/u);
  expect(screen.getByRole('link', { name: 'The Galtons' })).toHaveAttribute('href', '/trees');
  expect(screen.getByRole('link', { name: 'Add the first person' })).toHaveAttribute('href', `${router.state.location.pathname}/people/new`);
  expect(screen.getByRole('link', { name: 'Import a GEDCOM file' })).toHaveAttribute('href', `${router.state.location.pathname}/transfer`);
});

test('a blank family tree name is refused on its field', async () => {
  fakeBackend.seed();
  fakeBackend.signIn(MEMBER_VIEWER);
  const { router, user } = renderApp('/');
  await user.type(await screen.findByRole('textbox', NAME_FIELD), '   ');
  await user.click(screen.getByRole('button', { name: 'Start the family tree' }));
  expect(await screen.findByText(NAME_RULE)).toBeInTheDocument();
  expect(screen.getByRole('textbox', NAME_FIELD)).toHaveAttribute('aria-invalid', 'true');
  expect(router.state.location.pathname).toBe('/');
});

test('the refusal of a family tree name goes away once the name is changed', async () => {
  fakeBackend.seed();
  fakeBackend.signIn(MEMBER_VIEWER);
  const { user } = renderApp('/');
  await user.type(await screen.findByRole('textbox', NAME_FIELD), '   ');
  await user.click(screen.getByRole('button', { name: 'Start the family tree' }));
  expect(await screen.findByText(NAME_RULE)).toBeInTheDocument();
  await user.type(screen.getByRole('textbox', NAME_FIELD), 'G');
  expect(screen.queryByText(NAME_RULE)).not.toBeInTheDocument();
  expect(screen.getByRole('textbox', NAME_FIELD)).not.toHaveAttribute('aria-invalid', 'true');
});

test('a second Start while the first is on its way starts one family tree', async () => {
  fakeBackend.seed();
  fakeBackend.signIn(MEMBER_VIEWER);
  const releaseStart = holdStartAnswer();
  const changeRequests = recordChangeRequests();
  const { user } = renderApp('/');
  await user.type(await screen.findByRole('textbox', NAME_FIELD), 'The Galtons');
  await user.click(screen.getByRole('button', { name: 'Start the family tree' }));
  await user.click(await screen.findByRole('button', { name: 'Starting…' }));
  releaseStart();
  expect(await screen.findByRole('heading', { level: 1, name: 'Start your family tree' })).toBeInTheDocument();
  expect(changeRequests).toEqual(['POST /api/trees/']);
});

test('an unreachable server can be retried from the home page', async () => {
  mockServer.use(http.get('/api/trees/', () => apiErrorResponse(503, { code: 'identity.unavailable', message: 'The sign-in service cannot be reached.' })));
  const { router, user } = renderApp('/');
  expect(await screen.findByRole('heading', { level: 1, name: 'Cannot reach the server' })).toBeInTheDocument();
  mockServer.resetHandlers();
  await user.click(screen.getByRole('button', { name: 'Try again' }));
  await waitFor(() => {
    expect(router.state.location.pathname).toBe(CHARLES_TOWER_PATH);
  });
});

function holdStartAnswer(): () => void {
  let release = (): void => undefined;
  const released = new Promise<void>((resolve) => {
    release = resolve;
  });
  mockServer.use(
    http.post('/api/trees/', async () => {
      await released;
    }),
  );
  return release;
}
