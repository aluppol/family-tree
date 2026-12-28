import { screen, waitFor } from '@testing-library/react';
import { http } from 'msw';
import { expect, test } from 'vitest';
import { DARWIN_IDS, DARWIN_TREE_PATH, HUXLEY_TREE_PATH, MEMBER_VIEWER, darwinFamily, emptyFamily, huxleyFamily, storedPerson } from '../../test/fixtures';
import { apiErrorResponse } from '../../test/handlers';
import { fakeBackend, mockServer, setUpMockServer } from '../../test/mockServer';
import { renderApp } from '../../test/renderApp';

setUpMockServer();

test('a family tree opens the time tower on the home person', async () => {
  const { router } = renderApp(DARWIN_TREE_PATH);
  await waitFor(() => {
    expect(router.state.location.pathname).toBe(`${DARWIN_TREE_PATH}/tower/${String(DARWIN_IDS.charles)}`);
  });
});

test('without a home person the tree opens on the first person in the list', async () => {
  fakeBackend.seed({
    ...emptyFamily(),
    people: [storedPerson({ id: 8, givenNames: 'Emma', surname: 'Wedgwood' }), storedPerson({ id: 9, givenNames: 'Robert', surname: 'Darwin' })],
  });
  fakeBackend.signIn(MEMBER_VIEWER);
  const { router } = renderApp(DARWIN_TREE_PATH);
  await waitFor(() => {
    expect(router.state.location.pathname).toBe(`${DARWIN_TREE_PATH}/tower/9`);
  });
});

test('an empty tree invites to add the first person or import a file', async () => {
  fakeBackend.seed(emptyFamily());
  fakeBackend.signIn(MEMBER_VIEWER);
  renderApp(DARWIN_TREE_PATH);
  expect(await screen.findByRole('heading', { level: 1, name: 'Start your family tree' })).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Add the first person' })).toHaveAttribute('href', `${DARWIN_TREE_PATH}/people/new`);
  expect(screen.getByRole('link', { name: 'Import a GEDCOM file' })).toHaveAttribute('href', `${DARWIN_TREE_PATH}/transfer`);
});

test('an unreachable server can be retried from the tree home page', async () => {
  mockServer.use(http.get('/api/trees/:treeId/', () => apiErrorResponse(503, { code: 'identity.unavailable', message: 'The sign-in service cannot be reached.' })));
  const { router, user } = renderApp(DARWIN_TREE_PATH);
  expect(await screen.findByRole('heading', { level: 1, name: 'Cannot reach the server' })).toBeInTheDocument();
  expect(screen.getByRole('alert')).toHaveTextContent('The sign-in service cannot be reached.');
  mockServer.resetHandlers();
  await user.click(screen.getByRole('button', { name: 'Try again' }));
  await waitFor(() => {
    expect(router.state.location.pathname).toBe(`${DARWIN_TREE_PATH}/tower/${String(darwinFamily().homePersonId)}`);
  });
});

test('a family tree that is not the viewer’s shows the server’s refusal instead of its tower', async () => {
  fakeBackend.seed(darwinFamily(), huxleyFamily());
  const { router } = renderApp(HUXLEY_TREE_PATH);
  expect(await screen.findByRole('heading', { level: 1, name: 'Not found' })).toBeInTheDocument();
  expect(screen.getByRole('alert')).toHaveTextContent('This family tree does not exist, or you are not one of its members.');
  expect(router.state.location.pathname).toBe(HUXLEY_TREE_PATH);
});
