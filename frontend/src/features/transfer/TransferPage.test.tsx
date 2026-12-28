import { screen, within } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { expect, test } from 'vitest';
import { DARWIN_TREE_API_PATH, DARWIN_TREE_ID, DARWIN_TREE_PATH, MEMBER_VIEWER, memberDarwinFamily } from '../../test/fixtures';
import { apiErrorResponse } from '../../test/handlers';
import { fakeBackend, mockServer, setUpMockServer } from '../../test/mockServer';
import { renderApp } from '../../test/renderApp';

setUpMockServer();

const SMALL_GEDCOM = new File(['0 HEAD\n1 GEDC\n2 VERS 5.5.1\n0 TRLR\n'], 'small.ged', { type: 'application/octet-stream' });

test('a file is previewed with its counts and skipped records before it is imported', async () => {
  const { user } = renderApp(`${DARWIN_TREE_PATH}/transfer`);
  await user.upload(await screen.findByLabelText('Choose a file'), SMALL_GEDCOM);
  expect(await screen.findByText('small.ged is ready to import.')).toBeInTheDocument();
  expect(screen.getByText('People', { selector: 'dt' }).nextElementSibling).toHaveTextContent('3');
  expect(screen.getByText('Parent links', { selector: 'dt' }).nextElementSibling).toHaveTextContent('2');
  expect(screen.getByText('1 record will be skipped')).toBeInTheDocument();
  expect(screen.getByText('line 42')).toBeInTheDocument();
  const peopleBefore = fakeBackend.getTree(DARWIN_TREE_ID).familyTreeOverview().people_count;
  await user.click(screen.getByRole('button', { name: 'Import 3 people' }));
  expect(await screen.findByText('Imported 3 people, 2 parent links and 1 marriage.')).toBeInTheDocument();
  expect(fakeBackend.getTree(DARWIN_TREE_ID).familyTreeOverview().people_count).toBe(peopleBefore + 3);
  expect(screen.getByRole('link', { name: 'Show the tree' })).toHaveAttribute('href', expect.stringMatching(/^\/trees\/40\/tower\/\d+$/));
  await user.click(screen.getByRole('button', { name: 'Import another file' }));
  expect(screen.getByLabelText('Choose a file')).toBeInTheDocument();
});

test('a report that lists only the first skipped records says how many more there are', async () => {
  const skipped = [
    { location: '@F1@ HUSB', reason: 'The family has 2 HUSB lines; a family has one, so only the first is imported.' },
    { location: '@F2@ CHIL', reason: 'The family lists 102 children; only the first 100 are imported.' },
  ];
  const report = { people_count: 3, parent_link_count: 2, partnership_count: 1, photo_count: 0, skipped, skipped_count: 250 };
  mockServer.use(http.post('/api/trees/:treeId/gedcom/preview/', () => HttpResponse.json(report)));
  const { user } = renderApp(`${DARWIN_TREE_PATH}/transfer`);
  await user.upload(await screen.findByLabelText('Choose a file'), SMALL_GEDCOM);
  expect(await screen.findByText('250 records will be skipped')).toBeInTheDocument();
  expect(screen.getByText('@F2@ CHIL')).toBeInTheDocument();
  expect(screen.getByText('and 248 more records')).toBeInTheDocument();
});

test('an unreadable file is explained and another file can be chosen', async () => {
  mockServer.use(http.post('/api/trees/:treeId/gedcom/preview/', () => apiErrorResponse(400, { code: 'gedcom.unreadable', message: 'This is not a GEDCOM file.' })));
  const { user } = renderApp(`${DARWIN_TREE_PATH}/transfer`);
  await user.upload(await screen.findByLabelText('Choose a file'), new File(['hello'], 'notes.ged'));
  expect(await screen.findByRole('alert')).toHaveTextContent('This is not a GEDCOM file.');
  expect(screen.getByLabelText('Choose another file')).toBeInTheDocument();
});

test('a failed import keeps the preview and shows why', async () => {
  mockServer.use(http.post('/api/trees/:treeId/gedcom/import/', () => apiErrorResponse(400, { code: 'family_tree.limit_reached', message: 'Your tree cannot hold more people.' })));
  const { user } = renderApp(`${DARWIN_TREE_PATH}/transfer`);
  await user.upload(await screen.findByLabelText('Choose a file'), SMALL_GEDCOM);
  await user.click(await screen.findByRole('button', { name: 'Import 3 people' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Your tree cannot hold more people.');
  expect(screen.getByText('small.ged is ready to import.')).toBeInTheDocument();
});

test('a guest is told how large a file the demo sandbox takes', async () => {
  renderApp(`${DARWIN_TREE_PATH}/transfer`);
  expect(await screen.findByText(/\(\.gdz or \.zip\), up to 2 MB\./)).toBeInTheDocument();
});

test('a member is told how large a file their tree takes', async () => {
  fakeBackend.seed(memberDarwinFamily());
  fakeBackend.signIn(MEMBER_VIEWER);
  renderApp(`${DARWIN_TREE_PATH}/transfer`);
  expect(await screen.findByText(/\(\.gdz or \.zip\), up to 20 MB\./)).toBeInTheDocument();
});

test('the tree can be exported in three formats', async () => {
  renderApp(`${DARWIN_TREE_PATH}/transfer`);
  const exportSection = await screen.findByRole('region', { name: 'Export your tree' });
  expect(within(exportSection).getByRole('link', { name: 'GEDCOM 7.0' })).toHaveAttribute('href', `${DARWIN_TREE_API_PATH}/gedcom/export/?format=gedcom-7.0`);
  expect(within(exportSection).getByRole('link', { name: 'GEDCOM 5.5.1' })).toHaveAttribute('href', `${DARWIN_TREE_API_PATH}/gedcom/export/?format=gedcom-5.5.1`);
  expect(within(exportSection).getByRole('link', { name: 'GEDZIP' })).toHaveAttribute('href', `${DARWIN_TREE_API_PATH}/gedcom/export/?format=gedzip`);
});
