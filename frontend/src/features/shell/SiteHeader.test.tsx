import { screen, waitFor, within } from '@testing-library/react';
import { expect, test } from 'vitest';
import { DARWIN_TREE_PATH } from '../../test/fixtures';
import { setUpMockServer } from '../../test/mockServer';
import { renderApp } from '../../test/renderApp';

setUpMockServer();

test('on a family tree page the header names the tree and links it to the family trees page', async () => {
  renderApp(`${DARWIN_TREE_PATH}/people`);
  expect(await screen.findByRole('link', { name: 'The Darwins' })).toHaveAttribute('href', '/trees');
  expect(screen.getByRole('link', { name: 'Family Tree' })).toHaveAttribute('href', '/');
});

test('choosing the tree name opens the family trees page', async () => {
  const { user, router } = renderApp(`${DARWIN_TREE_PATH}/people`);
  await user.click(await screen.findByRole('link', { name: 'The Darwins' }));
  await waitFor(() => {
    expect(router.state.location.pathname).toBe('/trees');
  });
});

test('away from a family tree the header names the app and lists no tree sections', async () => {
  renderApp('/no/such/page');
  expect(await screen.findByRole('heading', { level: 1, name: 'Page not found' })).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Family Tree' })).toHaveAttribute('href', '/');
  expect(screen.queryByRole('navigation', { name: 'Main' })).not.toBeInTheDocument();
  expect(within(screen.getByRole('banner')).getByRole('link', { name: 'Sign out' })).toBeInTheDocument();
});
