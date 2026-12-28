import { screen, waitFor, within } from '@testing-library/react';
import type { UserEvent } from '@testing-library/user-event';
import { HttpResponse, http } from 'msw';
import { expect, onTestFinished, test } from 'vitest';
import type { CandidateRelation } from '../../test/fakeBackend';
import { DARWIN_IDS, DARWIN_TREE_ID, DARWIN_TREE_PATH } from '../../test/fixtures';
import { apiErrorResponse } from '../../test/handlers';
import { fakeBackend, mockServer, setUpMockServer } from '../../test/mockServer';
import { renderApp } from '../../test/renderApp';

setUpMockServer();

interface HeldCandidatesAnswer {
  release: () => void;
  requestedSearches: readonly string[];
  answeredSearches: readonly string[];
}

const NEW_CHILD_ROW = 'Add “Marianne Darwin” as a new person';

async function openAddChildOfRobert(user: UserEvent): Promise<HTMLElement> {
  await user.click(within(await screen.findByRole('region', { name: 'Children' })).getByRole('button', { name: 'Add child' }));
  return screen.getByRole('dialog', { name: 'Add a child of Robert Waring Darwin' });
}

async function openAddParentOfEmma(user: UserEvent): Promise<HTMLElement> {
  await user.click(within(await screen.findByRole('region', { name: 'Parents' })).getByRole('button', { name: 'Add parent' }));
  return screen.getByRole('dialog', { name: 'Add a parent of Emma Wedgwood' });
}

function holdCandidatesAnswer(relation: CandidateRelation, heldSearch: string): HeldCandidatesAnswer {
  let release = (): void => undefined;
  const released = new Promise<void>((resolve) => {
    release = resolve;
  });
  const requestedSearches: string[] = [];
  const answeredSearches: string[] = [];
  mockServer.use(
    http.get<{ personId: string }>(`/api/trees/:treeId/people/:personId/${relation}-candidates/`, async ({ params, request }) => {
      const search = new URL(request.url).searchParams.get('search') ?? '';
      requestedSearches.push(search);
      if (search === heldSearch) {
        await released;
      }
      answeredSearches.push(search);
      return HttpResponse.json(fakeBackend.getTree(DARWIN_TREE_ID).candidates(Number(params.personId), relation, search));
    }),
  );
  return { release, requestedSearches, answeredSearches };
}

async function pasteIntoSearch(user: UserEvent, dialog: HTMLElement, text: string): Promise<void> {
  await user.click(within(dialog).getByRole('combobox', { name: 'Person' }));
  await user.paste(text);
}

function offeredRows(dialog: HTMLElement): string[] {
  const suggestions = within(dialog).queryByRole('listbox', { name: 'Person' });
  return suggestions === null ? [] : within(suggestions).queryAllByRole('option').map((option) => option.textContent);
}

function recordOfferedRows(dialog: HTMLElement): string[][] {
  const states: string[][] = [];
  const observer = new MutationObserver(() => {
    states.push(offeredRows(dialog));
  });
  observer.observe(dialog, { subtree: true, childList: true, attributes: true, characterData: true });
  onTestFinished(() => {
    observer.disconnect();
  });
  return states;
}

test('a late answer for the empty search never puts people beside the typed name', async () => {
  const unfilteredSearch = holdCandidatesAnswer('child', '');
  const { user } = renderApp(`${DARWIN_TREE_PATH}/people/${String(DARWIN_IDS.robert)}`);
  const dialog = await openAddChildOfRobert(user);
  const offeredStates = recordOfferedRows(dialog);
  await pasteIntoSearch(user, dialog, 'Marianne Darwin');
  unfilteredSearch.release();
  await waitFor(() => {
    expect(unfilteredSearch.answeredSearches).toEqual(['', 'Marianne Darwin']);
  });
  await waitFor(() => {
    expect(offeredRows(dialog)).toEqual([NEW_CHILD_ROW]);
  });
  expect(offeredStates.filter((rows) => rows.length > 1)).toEqual([]);
});

test('people found for an earlier text are not offered while the new text is searched', async () => {
  const { user } = renderApp(`${DARWIN_TREE_PATH}/people/${String(DARWIN_IDS.emma)}`);
  const dialog = await openAddParentOfEmma(user);
  const search = within(dialog).getByRole('combobox', { name: 'Person' });
  await user.type(search, 'darwin');
  expect(await within(dialog).findByRole('option', { name: /^Charles Robert Darwin/ })).toBeInTheDocument();
  await user.type(search, ' allen');
  expect(offeredRows(dialog)).toEqual([]);
  expect(within(dialog).getByRole('status')).toHaveTextContent('Searching…');
  expect(await within(dialog).findByRole('option', { name: 'Add “darwin allen” as a new person' })).toBeInTheDocument();
  expect(offeredRows(dialog)).toEqual(['Add “darwin allen” as a new person']);
  expect(within(dialog).getByRole('status')).toHaveTextContent('1 suggestion available.');
});

test('the typed name is offered only together with the people found for it', async () => {
  const robertSearch = holdCandidatesAnswer('parent', 'robert');
  const { user } = renderApp(`${DARWIN_TREE_PATH}/people/${String(DARWIN_IDS.emma)}`);
  const dialog = await openAddParentOfEmma(user);
  await pasteIntoSearch(user, dialog, 'robert');
  await waitFor(() => {
    expect(robertSearch.requestedSearches).toContain('robert');
  });
  expect(offeredRows(dialog)).toEqual([]);
  expect(within(dialog).getByRole('status')).toHaveTextContent('Searching…');
  robertSearch.release();
  expect(await within(dialog).findByRole('option', { name: /^Robert Waring Darwin/ })).toBeInTheDocument();
  expect(offeredRows(dialog)).toEqual([expect.stringContaining('Charles Robert Darwin'), expect.stringContaining('Robert Waring Darwin'), 'Add “robert” as a new person']);
});

test('when the search fails the typed name is still offered as a new person', async () => {
  mockServer.use(http.get('/api/trees/:treeId/people/:personId/child-candidates/', () => apiErrorResponse(500, { code: 'server.error', message: 'Something went wrong on our side; try again.' })));
  const { user } = renderApp(`${DARWIN_TREE_PATH}/people/${String(DARWIN_IDS.robert)}`);
  const dialog = await openAddChildOfRobert(user);
  await user.type(within(dialog).getByRole('combobox', { name: 'Person' }), 'Marianne Darwin');
  await user.click(await within(dialog).findByRole('option', { name: NEW_CHILD_ROW }));
  expect(within(dialog).getByRole('textbox', { name: 'Given names' })).toHaveValue('Marianne');
  expect(within(dialog).getByRole('textbox', { name: 'Surname' })).toHaveValue('Darwin');
});
