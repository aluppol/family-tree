import { act, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, test } from 'vitest';
import { DARWIN_IDS, DARWIN_TREE_ID, DARWIN_TREE_PATH, HUXLEY_IDS, HUXLEY_TREE_PATH, MEMBER_VIEWER, huxleyFamily, memberDarwinFamily } from './test/fixtures';
import { fakeBackend, setUpMockServer } from './test/mockServer';
import { renderApp } from './test/renderApp';

setUpMockServer();

describe('addresses from before shared trees', () => {
  test.each(['/tower/1', '/tree/1', '/people', '/people/new', '/people/3/edit', '/transfer'])('%s goes to the home page, which opens the family tree', async (retiredPath) => {
    const { router } = renderApp(retiredPath);
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`${DARWIN_TREE_PATH}/tower/${String(DARWIN_IDS.charles)}`);
    });
  });
});

describe('the family tree in the address', () => {
  test('decides which tree a page shows', async () => {
    seedAMemberOfTheDarwinsAndTheHuxleys();
    renderApp(`${HUXLEY_TREE_PATH}/people`);
    expect(await screen.findByRole('link', { name: /Thomas Henry Huxley/ })).toHaveAttribute('href', `${HUXLEY_TREE_PATH}/people/${String(HUXLEY_IDS.thomas)}`);
    expect(screen.queryByRole('link', { name: /Charles Robert Darwin/ })).not.toBeInTheDocument();
    expect(await screen.findByRole('link', { name: 'The Huxleys' })).toBeInTheDocument();
    expect(within(screen.getByRole('navigation', { name: 'Main' })).getByRole('link', { name: 'People' })).toHaveAttribute('href', `${HUXLEY_TREE_PATH}/people`);
  });

  test('keeps a tab on its tree when another device opens a different tree', async () => {
    seedAMemberOfTheDarwinsAndTheHuxleys();
    const { router } = renderApp(`${HUXLEY_TREE_PATH}/people`);
    await screen.findByRole('link', { name: /Thomas Henry Huxley/ });
    fakeBackend.openFamilyTree(DARWIN_TREE_ID);
    await act(() => router.navigate(HUXLEY_TREE_PATH));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`${HUXLEY_TREE_PATH}/tower/${String(HUXLEY_IDS.thomas)}`);
    });
  });

  test('follows the tab to another tree with that tree’s name and people', async () => {
    seedAMemberOfTheDarwinsAndTheHuxleys();
    const { router } = renderApp(`${HUXLEY_TREE_PATH}/people`);
    expect(await screen.findByRole('link', { name: 'The Huxleys' })).toBeInTheDocument();
    await act(() => router.navigate(`${DARWIN_TREE_PATH}/people`));
    expect(await screen.findByRole('link', { name: 'The Darwins' })).toBeInTheDocument();
    expect(await screen.findByRole('link', { name: /Charles Robert Darwin/ })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /Thomas Henry Huxley/ })).not.toBeInTheDocument();
  });
});

describe('page not found', () => {
  test.each(['/trees/darwins/people', '/trees/0', '/trees/-4/transfer', '/trees/0x28/people', '/trees/4e1', '/trees/40.0/transfer', '/trees/040', '/trees/+40'])('%s, without a tree number as the app writes it, shows page not found', async (path) => {
    renderApp(path);
    expect(await screen.findByRole('heading', { level: 1, name: 'Page not found' })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Browse people' })).not.toBeInTheDocument();
  });

  test('a person missing from the tree shows page not found with the way to the tree’s people', async () => {
    renderApp(`${DARWIN_TREE_PATH}/tower/999`);
    expect(await screen.findByRole('heading', { level: 1, name: 'Page not found' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Browse people' })).toHaveAttribute('href', `${DARWIN_TREE_PATH}/people`);
  });

  test.each(['tower/01', 'cards/0x1', 'people/1.0', 'people/1e0/edit'])('%s, without a person number as the app writes it, shows page not found with the way to the tree’s people', async (personPath) => {
    renderApp(`${DARWIN_TREE_PATH}/${personPath}`);
    expect(await screen.findByRole('heading', { level: 1, name: 'Page not found' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Browse people' })).toHaveAttribute('href', `${DARWIN_TREE_PATH}/people`);
  });
});

function seedAMemberOfTheDarwinsAndTheHuxleys(): void {
  fakeBackend.seed(memberDarwinFamily(), huxleyFamily());
  fakeBackend.signIn(MEMBER_VIEWER);
}
