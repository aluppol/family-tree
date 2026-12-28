import { type Locator, type Page, expect, test } from '@playwright/test';
import { type PageUnderTest, severeAccessibilityViolationsOf } from './support/accessibility';
import { sandboxPath } from './support/familyTree';
import { LANGUAGE_NAMES, languageSwitcher, sidewaysOverflow } from './support/languages';

const PHONE_WIDTH = 390;

test.use({ viewport: { width: PHONE_WIDTH, height: 844 }, isMobile: true, hasTouch: true });

const SANDBOX_NAME = 'Rulers of Russia';
const NEW_SANDBOX_NAME = 'The Romanovs and every house they married into';
const INVITATION_TOKEN = 'guest-opens-an-invitation-link-made-for-e2e';

const PAGES: PageUnderTest[] = [
  { name: 'the family trees page', open: openFamilyTrees },
  { name: 'the tree settings', open: openTreeSettings },
  { name: 'the join page of a guest', open: openJoinPageAsGuest },
];

test('on a phone the header holds the mark, the cut tree name, Menu and the three flags without sideways scrolling', async ({ page }) => {
  await page.goto(await sandboxPath(page, '/people'));
  await expect(page.getByRole('heading', { level: 1, name: 'People' })).toBeVisible();
  const header = page.getByRole('banner');
  const treeName = header.getByRole('link', { name: SANDBOX_NAME });
  const flags = LANGUAGE_NAMES.map((name) => languageSwitcher(page).getByRole('button', { name }));
  for (const part of [header.getByRole('link', { name: 'Family Tree' }), treeName, header.getByRole('button', { name: 'Menu' }), ...flags]) {
    await expectInsideTheHeader(part, header);
  }
  expect(await treeName.evaluate((link) => link.scrollWidth > link.clientWidth)).toBe(true);
  expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0);
});

test('on a phone the sandbox is renamed in its settings and back, and its sharing needs an own account', async ({ page }) => {
  await page.goto(await sandboxPath(page, '/people'));
  await page.getByRole('button', { name: 'Menu' }).click();
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Tree settings' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Tree settings' })).toBeVisible();
  await expect(page.getByText('Sharing needs your own account.')).toBeVisible();
  await renameSandbox(page, NEW_SANDBOX_NAME);
  await renameSandbox(page, SANDBOX_NAME);
});

for (const pageUnderTest of PAGES) {
  test(`on a phone ${pageUnderTest.name} has no serious or critical accessibility violations`, async ({ page }) => {
    await pageUnderTest.open(page);
    expect(await severeAccessibilityViolationsOf(page)).toEqual([]);
  });
}

async function expectInsideTheHeader(part: Locator, header: Locator): Promise<void> {
  await expect(part).toBeVisible();
  const partBox = await part.boundingBox();
  const headerBox = await header.boundingBox();
  expect(partBox?.x).toBeGreaterThanOrEqual(0);
  expect((partBox?.x ?? 0) + (partBox?.width ?? 0)).toBeLessThanOrEqual(PHONE_WIDTH);
  expect(partBox?.y).toBeGreaterThanOrEqual(headerBox?.y ?? 0);
  expect((partBox?.y ?? 0) + (partBox?.height ?? 0)).toBeLessThanOrEqual((headerBox?.y ?? 0) + (headerBox?.height ?? 0));
}

async function renameSandbox(page: Page, name: string): Promise<void> {
  await page.getByRole('textbox', { name: 'Family tree name' }).fill(name);
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByRole('banner').getByRole('link', { name })).toBeVisible();
  await page.reload();
  await expect(page.getByRole('textbox', { name: 'Family tree name' })).toHaveValue(name);
  await expect(page.getByRole('banner').getByRole('link', { name })).toBeVisible();
}

async function openFamilyTrees(page: Page): Promise<void> {
  await page.goto('/trees');
  await expect(page.getByRole('heading', { level: 1, name: 'Family trees' })).toBeVisible();
  await expect(page.getByRole('list', { name: 'Your family trees' }).getByRole('link', { name: new RegExp(SANDBOX_NAME) })).toBeVisible();
}

async function openTreeSettings(page: Page): Promise<void> {
  await page.goto(await sandboxPath(page, '/settings'));
  await expect(page.getByRole('heading', { level: 1, name: 'Tree settings' })).toBeVisible();
  await expect(page.getByText('Sharing needs your own account.')).toBeVisible();
}

async function openJoinPageAsGuest(page: Page): Promise<void> {
  await page.goto(`/join/${INVITATION_TOKEN}`);
  await page.waitForURL(/\/join$/);
  await expect(page.getByText('Sign in with your own account to join a family tree.')).toBeVisible();
  await expect(page.getByRole('link', { name: 'Sign in with another account' })).toBeVisible();
}
