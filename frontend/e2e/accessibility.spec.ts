import { type Page, expect, test } from '@playwright/test';
import { type PageUnderTest, severeAccessibilityViolationsOf } from './support/accessibility';
import { HOME_PERSON_NAME, openHomeCards, openHomeTower, sandboxPath } from './support/familyTree';

const PAGES: PageUnderTest[] = [
  { name: 'the people list', open: (page) => openPage(page, { path: '/people', heading: 'People' }) },
  { name: 'the new person form', open: (page) => openPage(page, { path: '/people/new', heading: 'Add a person' }) },
  { name: 'import and export', open: (page) => openPage(page, { path: '/transfer', heading: 'Import & export' }) },
  { name: 'the time tower', open: openHomeTower },
  { name: 'the cards view', open: openHomeCards },
  { name: 'a profile', open: openHomeProfile },
];

for (const pageUnderTest of PAGES) {
  test(`${pageUnderTest.name} has no serious or critical accessibility violations`, async ({ page }) => {
    await pageUnderTest.open(page);
    expect(await severeAccessibilityViolationsOf(page)).toEqual([]);
  });
}

async function openPage(page: Page, { path, heading }: { path: string; heading: string }): Promise<void> {
  await page.goto(await sandboxPath(page, path));
  await expect(page.getByRole('heading', { level: 1, name: heading })).toBeVisible();
  await expect(page.getByRole('status').filter({ hasText: /Loading/ })).toHaveCount(0);
}

async function openHomeProfile(page: Page): Promise<void> {
  await openHomeTower(page);
  await page.getByRole('link', { name: 'Profile' }).click();
  await expect(page.getByRole('heading', { level: 1, name: HOME_PERSON_NAME })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Children' })).toBeVisible();
}
