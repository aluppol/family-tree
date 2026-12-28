import { act, screen, waitFor } from '@testing-library/react';
import { expect, test } from 'vitest';
import type { Person, PersonProfile } from '../../api/types';
import { DARWIN_IDS, DARWIN_TREE_API_PATH, DARWIN_TREE_ID, DARWIN_TREE_PATH } from '../../test/fixtures';
import { fakeBackend, recordChangeRequests, setUpMockServer } from '../../test/mockServer';
import { renderApp } from '../../test/renderApp';

setUpMockServer();

const EMMA_EDIT_PATH = `${DARWIN_TREE_PATH}/people/${String(DARWIN_IDS.emma)}/edit`;
const CHANGED_MEANWHILE = 'Someone changed this person while you were editing; reload to see the change.';

function profileOf(person: Person): PersonProfile {
  return { given_names: person.given_names, surname: person.surname, sex: person.sex, birth: person.birth, death: person.death, biography: person.biography };
}

function emma(): Person {
  const person = fakeBackend.getTree(DARWIN_TREE_ID).person(DARWIN_IDS.emma);
  if (person === undefined) {
    throw new Error('The Darwin tree has no Emma.');
  }
  return person;
}

function saveAsAnotherMember(change: Partial<PersonProfile>): void {
  fakeBackend.getTree(DARWIN_TREE_ID).updatePerson(DARWIN_IDS.emma, { ...profileOf(emma()), ...change });
}

test('a save from the version the form loaded is written and opens the profile', async () => {
  const { user, router } = renderApp(EMMA_EDIT_PATH);
  const birthPlace = await screen.findByRole('textbox', { name: 'Place of birth (optional)' });
  await user.clear(birthPlace);
  await user.type(birthPlace, 'Maer');
  await user.click(screen.getByRole('button', { name: 'Save changes' }));
  await waitFor(() => {
    expect(router.state.location.pathname).toBe(`${DARWIN_TREE_PATH}/people/${String(DARWIN_IDS.emma)}`);
  });
  expect(emma().birth.place).toBe('Maer');
});

test('a save after another member saved the same person is refused and writes nothing, also when the page fetched the newer person meanwhile', async () => {
  const { user, router, queryClient } = renderApp(EMMA_EDIT_PATH);
  const birthPlace = await screen.findByRole('textbox', { name: 'Place of birth (optional)' });
  saveAsAnotherMember({ surname: 'Darwin' });
  await act(() => queryClient.refetchQueries());
  await user.clear(birthPlace);
  await user.type(birthPlace, 'Maer');
  await user.click(screen.getByRole('button', { name: 'Save changes' }));
  expect(await screen.findByRole('alert')).toHaveTextContent(CHANGED_MEANWHILE);
  expect(router.state.location.pathname).toBe(EMMA_EDIT_PATH);
  expect(emma().surname).toBe('Darwin');
  expect(emma().birth.place).toBe('Maer Hall, Staffordshire');
});

test('Reload loads the newer person into the form, and the next save is written', async () => {
  const changeRequests = recordChangeRequests();
  const { user, router } = renderApp(EMMA_EDIT_PATH);
  const birthPlace = await screen.findByRole('textbox', { name: 'Place of birth (optional)' });
  saveAsAnotherMember({ surname: 'Darwin' });
  await user.type(birthPlace, ' Hall');
  await user.click(screen.getByRole('button', { name: 'Save changes' }));
  await user.click(await screen.findByRole('button', { name: 'Reload' }));
  expect(await screen.findByDisplayValue('Darwin')).toBe(screen.getByRole('textbox', { name: 'Surname' }));
  expect(screen.getByRole('textbox', { name: 'Place of birth (optional)' })).toHaveValue('Maer Hall, Staffordshire');
  expect(screen.queryByText(CHANGED_MEANWHILE)).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Reload' })).not.toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Save changes' }));
  await waitFor(() => {
    expect(router.state.location.pathname).toBe(`${DARWIN_TREE_PATH}/people/${String(DARWIN_IDS.emma)}`);
  });
  const emmaPath = `${DARWIN_TREE_API_PATH}/people/${String(DARWIN_IDS.emma)}/`;
  expect(changeRequests).toEqual([`PUT ${emmaPath}`, `PUT ${emmaPath}`]);
});

test('another refusal shows its message without Reload', async () => {
  const { user } = renderApp(EMMA_EDIT_PATH);
  await screen.findByRole('group', { name: 'Date of birth' });
  fakeBackend.getTree(DARWIN_TREE_ID).deletePerson(DARWIN_IDS.emma);
  await user.click(screen.getByRole('button', { name: 'Save changes' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Nothing was found at this address.');
  expect(screen.queryByRole('button', { name: 'Reload' })).not.toBeInTheDocument();
});
