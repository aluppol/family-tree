import AxeBuilder from '@axe-core/playwright';
import type { Page } from '@playwright/test';

export interface PageUnderTest {
  name: string;
  open: (page: Page) => Promise<void>;
}

export async function severeAccessibilityViolationsOf(page: Page): Promise<string[]> {
  const axeReport = await new AxeBuilder({ page }).analyze();
  return axeReport.violations
    .filter((violation) => violation.impact === 'serious' || violation.impact === 'critical')
    .map((violation) => `${violation.id}: ${violation.help} at ${violation.nodes.map((node) => node.target.join(' ')).join(', ')}`);
}
