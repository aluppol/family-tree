import { screen, waitFor, within } from '@testing-library/react';
import type { UserEvent } from '@testing-library/user-event';
import { HttpResponse, http } from 'msw';
import { expect, test } from 'vitest';
import type { Refusal, Viewer } from '../../api/types';
import { DARWIN_TREE_ID, DARWIN_TREE_PATH, type FamilySeed, HUXLEY_MEMBERS, HUXLEY_TREE_PATH, MEMBER_VIEWER, darwinFamily, huxleyFamily, memberDarwinFamily, viewerOf } from '../../test/fixtures';
import { apiErrorResponse } from '../../test/handlers';
import { fakeBackend, mockServer, recordChangeRequests, recordRequests, setUpMockServer } from '../../test/mockServer';
import { renderApp } from '../../test/renderApp';

setUpMockServer();

const NAME_FIELD = { name: 'Family tree name' };

interface DestructiveAction {
  action: string;
  dialog: string;
  confirm: string;
  seed: () => FamilySeed;
  viewer: Viewer;
  treePath: string;
  method: 'delete' | 'post';
  route: string;
  request: string;
  refusal: Refusal & { status: number };
  prepareConfirm: (dialog: HTMLElement, user: UserEvent) => Promise<void>;
}

const NOTHING_TO_CHOOSE = (): Promise<void> => Promise.resolve();

const DESTRUCTIVE_ACTIONS: DestructiveAction[] = [
  {
    action: 'Remove Aldous Huxley',
    dialog: 'Remove Aldous Huxley?',
    confirm: 'Remove from the tree',
    seed: huxleyFamily,
    viewer: viewerOf(HUXLEY_MEMBERS.julian),
    treePath: HUXLEY_TREE_PATH,
    method: 'delete',
    route: '/api/trees/:treeId/members/:memberId/',
    request: 'DELETE /api/trees/60/members/604/',
    refusal: { status: 403, code: 'tree_membership.not_below_in_invite_chain', message: 'You can remove only the people you invited and the people they invited.' },
    prepareConfirm: NOTHING_TO_CHOOSE,
  },
  {
    action: 'Cancel link Aldous Huxley',
    dialog: 'Cancel this invitation link?',
    confirm: 'Cancel the link',
    seed: huxleyFamily,
    viewer: viewerOf(HUXLEY_MEMBERS.julian),
    treePath: HUXLEY_TREE_PATH,
    method: 'delete',
    route: '/api/trees/:treeId/invitations/:invitationId/',
    request: 'DELETE /api/trees/60/invitations/74/',
    refusal: { status: 403, code: 'tree_invitation.not_below_in_invite_chain', message: 'You can cancel only your own invitation links and those of the people you invited.' },
    prepareConfirm: NOTHING_TO_CHOOSE,
  },
  {
    action: 'Leave the family tree',
    dialog: 'Leave “The Huxleys”?',
    confirm: 'Leave',
    seed: huxleyFamily,
    viewer: viewerOf(HUXLEY_MEMBERS.julian),
    treePath: HUXLEY_TREE_PATH,
    method: 'delete',
    route: '/api/trees/:treeId/membership/',
    request: 'DELETE /api/trees/60/membership/',
    refusal: { status: 400, code: 'tree_membership.creator_must_hand_over', message: "You are this family tree's creator; hand it to another member before you leave." },
    prepareConfirm: NOTHING_TO_CHOOSE,
  },
  {
    action: 'Hand the family tree over',
    dialog: 'Hand “The Huxleys” over?',
    confirm: 'Hand over and leave',
    seed: huxleyFamily,
    viewer: viewerOf(HUXLEY_MEMBERS.leonard),
    treePath: HUXLEY_TREE_PATH,
    method: 'post',
    route: '/api/trees/:treeId/membership/hand-over/',
    request: 'POST /api/trees/60/membership/hand-over/',
    refusal: { status: 404, code: 'tree_membership.not_found', message: 'This person is not a member of this family tree.' },
    prepareConfirm: async (dialog, user) => {
      await user.selectOptions(within(dialog).getByRole('combobox', { name: 'New creator' }), 'Julian Huxley');
    },
  },
  {
    action: 'Delete the family tree',
    dialog: 'Delete “The Darwins”?',
    confirm: 'Delete for good',
    seed: memberDarwinFamily,
    viewer: MEMBER_VIEWER,
    treePath: DARWIN_TREE_PATH,
    method: 'delete',
    route: '/api/trees/:treeId/',
    request: 'DELETE /api/trees/40/',
    refusal: { status: 400, code: 'family_tree.has_other_members', message: 'Other members are in this family tree; remove them before you delete it.' },
    prepareConfirm: NOTHING_TO_CHOOSE,
  },
];

function seedTheDarwinsOfTheMember(): void {
  fakeBackend.seed(memberDarwinFamily());
  fakeBackend.signIn(MEMBER_VIEWER);
}

async function openTheDialogOf(destructiveAction: DestructiveAction): Promise<{ user: UserEvent; dialog: HTMLElement }> {
  fakeBackend.seed(destructiveAction.seed());
  fakeBackend.signIn(destructiveAction.viewer);
  const { user } = renderApp(`${destructiveAction.treePath}/settings`);
  await user.click(await screen.findByRole('button', { name: destructiveAction.action }));
  return { user, dialog: screen.getByRole('dialog', { name: destructiveAction.dialog }) };
}

async function saveTheName(user: UserEvent, name: string): Promise<void> {
  const nameField = await screen.findByRole('textbox', NAME_FIELD);
  await user.clear(nameField);
  await user.type(nameField, name);
  await user.click(within(screen.getByRole('region', { name: 'Name' })).getByRole('button', { name: 'Save' }));
}

test('a member renames the family tree without the spaces around the name, and the field and the header show the new name', async () => {
  seedTheDarwinsOfTheMember();
  const { user } = renderApp(`${DARWIN_TREE_PATH}/settings`);
  expect(await screen.findByRole('textbox', NAME_FIELD)).toHaveValue('The Darwins');
  await saveTheName(user, '  The Darwin-Wedgwoods  ');
  expect(await screen.findByRole('link', { name: 'The Darwin-Wedgwoods' })).toHaveAttribute('href', '/trees');
  expect(screen.getByRole('textbox', NAME_FIELD)).toHaveValue('The Darwin-Wedgwoods');
  expect(fakeBackend.getTree(DARWIN_TREE_ID).familyTreeSummary().name).toBe('The Darwin-Wedgwoods');
});

test('a name the server refuses is marked on the field only while the field holds it', async () => {
  seedTheDarwinsOfTheMember();
  const { user } = renderApp(`${DARWIN_TREE_PATH}/settings`);
  await saveTheName(user, ' ');
  const nameField = screen.getByRole('textbox', NAME_FIELD);
  await waitFor(() => {
    expect(nameField).toHaveAccessibleDescription("A family tree's name has 1 to 80 characters.");
  });
  await user.type(nameField, 'The Darwins');
  expect(nameField).not.toHaveAttribute('aria-invalid');
  expect(screen.getByRole('link', { name: 'The Darwins' })).toHaveAttribute('href', '/trees');
});

test('a rename that fails on the way says so, and saving again renames the tree', async () => {
  seedTheDarwinsOfTheMember();
  mockServer.use(http.put('/api/trees/:treeId/', () => apiErrorResponse(503, { code: 'server.error', message: 'The server failed.' }), { once: true }));
  const { user } = renderApp(`${DARWIN_TREE_PATH}/settings`);
  await saveTheName(user, 'The Darwin-Wedgwoods');
  expect(await within(screen.getByRole('region', { name: 'Name' })).findByRole('alert')).toHaveTextContent('Something went wrong on our side; try again.');
  await user.click(within(screen.getByRole('region', { name: 'Name' })).getByRole('button', { name: 'Save' }));
  expect(await screen.findByRole('link', { name: 'The Darwin-Wedgwoods' })).toHaveAttribute('href', '/trees');
});

test('a guest renames the sandbox and is told that sharing needs an own account, and no members or links are asked for', async () => {
  const requests = recordRequests();
  const { user } = renderApp(`${DARWIN_TREE_PATH}/settings`);
  expect(await screen.findByText('Sharing needs your own account.')).toBeInTheDocument();
  await saveTheName(user, 'My Darwins');
  expect(await screen.findByRole('link', { name: 'My Darwins' })).toHaveAttribute('href', '/trees');
  expect(screen.queryByRole('region', { name: 'Members' })).not.toBeInTheDocument();
  expect(requests.filter((request) => /\/(members|invitations)\//u.test(request))).toEqual([]);
});

test("a family tree that is not the viewer's shows the server's refusal instead of its settings", async () => {
  fakeBackend.seed(darwinFamily(), huxleyFamily());
  renderApp(`${HUXLEY_TREE_PATH}/settings`);
  expect(await screen.findByText('This family tree does not exist, or you are not one of its members.')).toBeInTheDocument();
  expect(screen.queryByRole('textbox', NAME_FIELD)).not.toBeInTheDocument();
});

test('settings that fail to load can be retried', async () => {
  seedTheDarwinsOfTheMember();
  mockServer.use(http.get('/api/trees/:treeId/', () => apiErrorResponse(500, { code: 'server.error', message: 'The server failed.' })));
  const { user } = renderApp(`${DARWIN_TREE_PATH}/settings`);
  expect(await screen.findByRole('heading', { level: 1, name: 'Cannot reach the server' })).toBeInTheDocument();
  mockServer.resetHandlers();
  await user.click(screen.getByRole('button', { name: 'Try again' }));
  expect(await screen.findByRole('textbox', NAME_FIELD)).toHaveValue('The Darwins');
});

test('Tree settings in the main navigation opens the settings of the family tree', async () => {
  seedTheDarwinsOfTheMember();
  const { router, user } = renderApp(`${DARWIN_TREE_PATH}/people`);
  await user.click(within(await screen.findByRole('navigation', { name: 'Main' })).getByRole('link', { name: 'Tree settings' }));
  expect(await screen.findByRole('heading', { level: 1, name: 'Tree settings' })).toBeInTheDocument();
  expect(router.state.location.pathname).toBe(`${DARWIN_TREE_PATH}/settings`);
});

test.each(DESTRUCTIVE_ACTIONS)('$action asks in its own dialog, and closing the dialog sends nothing', async (destructiveAction) => {
  const changeRequests = recordChangeRequests();
  const { user, dialog } = await openTheDialogOf(destructiveAction);
  expect(changeRequests).toEqual([]);
  await user.click(within(dialog).getByRole('button', { name: 'Cancel' }));
  await waitFor(() => {
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
  expect(changeRequests).toEqual([]);
});

test.each(DESTRUCTIVE_ACTIONS)('$action that the server refuses says why in its dialog, and confirming again goes through', async (destructiveAction) => {
  const { refusal } = destructiveAction;
  mockServer.use(http[destructiveAction.method](destructiveAction.route, () => apiErrorResponse(refusal.status, { code: refusal.code, message: refusal.message }), { once: true }));
  const { user, dialog } = await openTheDialogOf(destructiveAction);
  await destructiveAction.prepareConfirm(dialog, user);
  await user.click(within(dialog).getByRole('button', { name: destructiveAction.confirm }));
  expect(await within(dialog).findByRole('alert')).toHaveTextContent(refusal.message);
  await user.click(within(dialog).getByRole('button', { name: destructiveAction.confirm }));
  await waitFor(() => {
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
});

test.each(DESTRUCTIVE_ACTIONS)('$action sends one request however often its confirm button is pressed while the request runs', async (destructiveAction) => {
  let releaseTheAnswer = (): void => undefined;
  const heldAnswer = new Promise<void>((resolve) => {
    releaseTheAnswer = resolve;
  });
  mockServer.use(
    http[destructiveAction.method](destructiveAction.route, async () => {
      await heldAnswer;
      return new HttpResponse(null, { status: 204 });
    }),
  );
  const changeRequests = recordChangeRequests();
  const { user, dialog } = await openTheDialogOf(destructiveAction);
  await destructiveAction.prepareConfirm(dialog, user);
  await user.click(within(dialog).getByRole('button', { name: destructiveAction.confirm }));
  await user.click(await within(dialog).findByRole('button', { name: 'Working…' }));
  releaseTheAnswer();
  await waitFor(() => {
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
  expect(changeRequests).toEqual([destructiveAction.request]);
});

test('a rename is sent once however often Save is pressed while it runs', async () => {
  seedTheDarwinsOfTheMember();
  let releaseTheAnswer = (): void => undefined;
  const heldAnswer = new Promise<void>((resolve) => {
    releaseTheAnswer = resolve;
  });
  mockServer.use(
    http.put('/api/trees/:treeId/', async () => {
      await heldAnswer;
      return HttpResponse.json(fakeBackend.getTree(DARWIN_TREE_ID).rename('The Darwin-Wedgwoods'));
    }),
  );
  const changeRequests = recordChangeRequests();
  const { user } = renderApp(`${DARWIN_TREE_PATH}/settings`);
  await saveTheName(user, 'The Darwin-Wedgwoods');
  await user.click(await within(screen.getByRole('region', { name: 'Name' })).findByRole('button', { name: 'Saving…' }));
  releaseTheAnswer();
  expect(await screen.findByRole('link', { name: 'The Darwin-Wedgwoods' })).toHaveAttribute('href', '/trees');
  expect(changeRequests).toEqual([`PUT /api/trees/${String(DARWIN_TREE_ID)}/`]);
});
