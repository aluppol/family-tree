import { screen, waitFor, within } from '@testing-library/react';
import { expect, test } from 'vitest';
import { DARWIN_TREE_PATH, MEMBER_VIEWER, memberDarwinFamily } from '../../test/fixtures';
import { fakeBackend, setUpMockServer } from '../../test/mockServer';
import { renderApp } from '../../test/renderApp';

setUpMockServer();

const MENU_LINKS = ['Tree', 'People', 'Import & export', 'Tree settings', 'Sign out'];

function menuLinkNames(): string[] {
  const menu = document.getElementById(screen.getByRole('button', { name: 'Menu' }).getAttribute('aria-controls') ?? '');
  return menu === null ? [] : within(menu).getAllByRole('link').map((link) => link.textContent);
}

test('the header names the app, the viewer and the sections of the current family tree', async () => {
  renderApp(`${DARWIN_TREE_PATH}/people`);
  expect(screen.getByRole('link', { name: 'Family Tree' })).toHaveAttribute('href', '/');
  const navigation = screen.getByRole('navigation', { name: 'Main' });
  expect(within(navigation).getByRole('link', { name: 'Tree' })).toHaveAttribute('href', DARWIN_TREE_PATH);
  expect(within(navigation).getByRole('link', { name: 'People' })).toHaveAttribute('aria-current', 'page');
  expect(within(navigation).getByRole('link', { name: 'Import & export' })).toHaveAttribute('href', `${DARWIN_TREE_PATH}/transfer`);
  expect(within(navigation).getByRole('link', { name: 'Tree settings' })).toHaveAttribute('href', `${DARWIN_TREE_PATH}/settings`);
  expect(screen.getByRole('link', { name: 'Sign out' })).toHaveAttribute('href', '/oauth2/sign_out');
  expect(await screen.findByText('Demo Visitor')).toBeInTheDocument();
});

test('the mobile menu discloses the same links as the desktop header', async () => {
  const { user } = renderApp(`${DARWIN_TREE_PATH}/people`);
  const menuButton = screen.getByRole('button', { name: 'Menu' });
  const linksBeforeOpening = menuLinkNames();
  expect(menuButton).toHaveAttribute('aria-expanded', 'false');
  await user.click(menuButton);
  expect(menuButton).toHaveAttribute('aria-expanded', 'true');
  expect(menuLinkNames()).toEqual(linksBeforeOpening);
  expect(linksBeforeOpening).toEqual(MENU_LINKS);
});

test('the mobile menu closes after choosing a link', async () => {
  const { user, router } = renderApp(`${DARWIN_TREE_PATH}/people`);
  const menuButton = screen.getByRole('button', { name: 'Menu' });
  await user.click(menuButton);
  await user.click(within(screen.getByRole('navigation', { name: 'Main' })).getByRole('link', { name: 'Import & export' }));
  await waitFor(() => {
    expect(router.state.location.pathname).toBe(`${DARWIN_TREE_PATH}/transfer`);
  });
  expect(menuButton).toHaveAttribute('aria-expanded', 'false');
});

test('Escape closes the mobile menu and returns focus to its button', async () => {
  const { user } = renderApp(`${DARWIN_TREE_PATH}/people`);
  const menuButton = screen.getByRole('button', { name: 'Menu' });
  await user.click(menuButton);
  await user.keyboard('{Escape}');
  expect(menuButton).toHaveAttribute('aria-expanded', 'false');
  expect(menuButton).toHaveFocus();
});

test('the sandbox banner appears only in the demo sandbox', async () => {
  renderApp(`${DARWIN_TREE_PATH}/people`);
  expect(await screen.findByText('Demo sandbox — changes are reset every night.')).toBeInTheDocument();
});

test('a personal family tree has no sandbox banner', async () => {
  fakeBackend.seed(memberDarwinFamily());
  fakeBackend.signIn(MEMBER_VIEWER);
  renderApp(`${DARWIN_TREE_PATH}/people`);
  await screen.findByRole('link', { name: 'The Darwins' });
  expect(screen.queryByText('Demo sandbox — changes are reset every night.')).not.toBeInTheDocument();
});

test('a skip link leads to the main content and the footer links to the API, the source and the privacy notice', () => {
  renderApp(`${DARWIN_TREE_PATH}/transfer`);
  expect(screen.getByRole('link', { name: 'Skip to main content' })).toHaveAttribute('href', '#main-content');
  expect(screen.getByRole('main')).toHaveAttribute('id', 'main-content');
  const footer = screen.getByRole('contentinfo');
  expect(within(footer).getByRole('link', { name: 'API' })).toHaveAttribute('href', '/api/docs/');
  expect(within(footer).getByRole('link', { name: 'Source code' })).toHaveAttribute('href', 'https://github.com/aluppol/family-tree');
  expect(within(footer).getByRole('link', { name: 'Privacy and terms' })).toHaveAttribute('href', 'https://albert.luppol.com/privacy/');
});

test('each page sets the document title', async () => {
  renderApp(`${DARWIN_TREE_PATH}/transfer`);
  await waitFor(() => {
    expect(document.title).toBe('Import & export · Family Tree');
  });
});

test('an unknown address shows the not found page', async () => {
  renderApp('/no/such/page');
  expect(await screen.findByRole('heading', { level: 1, name: 'Page not found' })).toBeInTheDocument();
  expect(document.title).toBe('Page not found · Family Tree');
});

test('following a link moves focus to the main content of the new page', async () => {
  const { user } = renderApp(`${DARWIN_TREE_PATH}/people`);
  await screen.findByRole('list', { name: 'People in your tree' });
  await user.click(within(screen.getByRole('navigation', { name: 'Main' })).getByRole('link', { name: 'Import & export' }));
  await waitFor(() => {
    expect(screen.getByRole('main')).toHaveFocus();
  });
});
