import { Page, Locator } from '@playwright/test';
import { test, expect } from '../../src/fixtures';

// Read-only smoke: every main page loads its data with no failing API call or page error.
const pages: [string, (p: Page) => Locator][] = [
  ['/customers', (p) => p.getByRole('button', { name: 'Add New Customer' })],
  ['/projects/opportunities', (p) => p.getByRole('columnheader', { name: 'Regions' })],
  ['/projects/orders', (p) => p.getByText('Rows per page')],
  ['/projects/regions', (p) => p.getByRole('columnheader', { name: 'Sales regions' })],
  // Row labels sometimes render as raw keys (project.deletedReasons.*), so match the header.
  ['/projects/statistics', (p) => p.getByText('Reasons', { exact: true }).first()],
  ['/marketPlace?tab=air', (p) => p.getByRole('columnheader', { name: 'Owner' })],
  ['/statistics/silos', (p) => p.getByRole('columnheader', { name: 'Silo Level' })],
  ['/admin/users?size=10&state=active', (p) => p.getByRole('columnheader', { name: 'Email' })],
  ['/admin/company?tab=info', (p) => p.getByRole('columnheader', { name: 'Monday' })],
  ['/admin/costUnits?tab=office', (p) => p.getByRole('columnheader', { name: 'Accounting number' })],
  ['/admin/equipments?tab=silo', (p) => p.getByRole('columnheader', { name: 'Product Group' })],
  ['/admin/priceList?tab=silo', (p) => p.getByRole('button', { name: 'Create Price List' }).first()],
  ['/admin/storages', (p) => p.getByRole('region', { name: 'Map' })],
  ['/admin/suppliers', (p) => p.getByRole('columnheader', { name: 'Company name' })],
  ['/admin/alarmDLs', (p) => p.getByRole('button', { name: 'Add New Alarm DL' })],
];

test.describe('pages load (UI)', () => {
  for (const [path, marker] of pages) {
    test(`${path.split('?')[0]} loads @smoke`, { annotation: { type: 'description', description: `Signs in as super user on tenant SET and opens ${path.split('?')[0]}. Passes when the page shows its main content (a known column, button or map) and no data request fails and no script error happens while it loads.` } }, async ({ page, openAs }) => {
      const failures: string[] = [];
      page.on('response', (r) => { if (r.url().includes('/api/') && r.status() >= 400) failures.push(`${r.status()} ${r.request().method()} ${new URL(r.url()).pathname}`); });
      page.on('pageerror', (e) => failures.push(`page error: ${e.message}`));
      await openAs('super_user', path, { tenant: 'SET' });
      await expect(marker(page)).toBeVisible();
      await page.waitForLoadState('networkidle', { timeout: 10_000 }).catch(() => {});
      expect(failures).toEqual([]);
    });
  }
});
