import { Page } from '@playwright/test';
import { test, expect } from '../../src/fixtures';
import { money } from '../../src/ui/offer';

const iso = (d: Date) => d.toISOString().slice(0, 10);

async function tableRows(page: Page, firstHeader: string) {
  const table = page.getByRole('table').filter({ has: page.getByRole('columnheader', { name: firstHeader, exact: true }) });
  await expect(table.getByRole('row').nth(1)).toBeVisible();
  const rows = await table.getByRole('row').all();
  const out: string[][] = [];
  for (const r of rows.slice(1)) out.push(await r.getByRole('cell').allInnerTexts());
  return out;
}

const sum = (xs: number[]) => Math.round(xs.reduce((a, b) => a + b, 0) * 100) / 100;

// Read-only: the page is one GET /statisticsProjectSale.
test.describe('statistics (UI)', () => {
  test('sales totals by state and by category add up to the header @smoke', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET and opens Sales statistics for the last 3 months (read only). Passes when the header Quantity is above 0, the table by state includes Offered and Won, and the quantities and totals by state and by category both add up to the header Quantity and Total.' } }, async ({ page, openAs }) => {
    const to = new Date();
    const from = new Date(to.getTime() - 91 * 864e5);
    const loaded = page.waitForResponse((r) => r.url().includes('/api/statisticsProjectSale'));
    await openAs('super_user', `/statistics/sales?from=${iso(from)}&to=${iso(to)}`, { tenant: 'SET' });
    expect((await loaded).status()).toBe(200);

    // Header figures sit in the element after their label.
    const figure = (label: string) => page.getByText(label, { exact: true }).first().locator('xpath=following-sibling::*[1]');
    await expect(figure('Quantity')).not.toHaveText('0');
    const qty = await figure('Quantity').innerText();
    const total = await figure('Total').innerText();
    expect(Number(qty), 'projects in the last 3 months').toBeGreaterThan(0);

    const states = await tableRows(page, 'State');
    expect(states.map((r) => r[0].trim())).toEqual(expect.arrayContaining(['Offered', 'Won']));
    expect(sum(states.map((r) => money(r[1]))), 'state quantities').toBe(Number(qty));
    expect(sum(states.map((r) => money(r[3]))), 'state totals').toBeCloseTo(money(total), 1);

    const categories = await tableRows(page, 'Categories');
    expect(sum(categories.map((r) => money(r[1]))), 'category quantities').toBe(Number(qty));
    expect(sum(categories.map((r) => money(r[2]))), 'category totals').toBeCloseTo(money(total), 1);
  });

  test('probability filter narrows the header totals and survives a reload', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET and opens Sales statistics for the last 3 months. Filters Probability to one value: the header Quantity must not go up, and the quantities and totals by state must add up to the new header figures. Passes when after a reload the filter is still set ("Probability, 1 selected") with the same Quantity.' } }, async ({ page, openAs }) => {
    const to = new Date();
    const from = new Date(to.getTime() - 91 * 864e5);
    await openAs('super_user', `/statistics/sales?from=${iso(from)}&to=${iso(to)}`, { tenant: 'SET' });
    const figure = (label: string) => page.getByText(label, { exact: true }).first().locator('xpath=following-sibling::*[1]');
    await expect(figure('Quantity')).not.toHaveText('0');
    const allQty = Number(await figure('Quantity').innerText());

    await page.getByRole('button', { name: /^Probability/ }).click();
    const menu = page.getByRole('dialog', { name: 'Probability' });
    await menu.getByRole('checkbox').nth(1).click();
    await menu.getByRole('button', { name: 'Apply' }).click();
    await expect(page.getByRole('button', { name: 'Probability, 1 selected' })).toBeVisible();

    const qty = Number(await figure('Quantity').innerText());
    const total = money(await figure('Total').innerText());
    expect(qty).toBeLessThanOrEqual(allQty);
    const states = await tableRows(page, 'State');
    expect(sum(states.map((r) => money(r[1]))), 'state quantities').toBe(qty);
    expect(sum(states.map((r) => money(r[3]))), 'state totals').toBeCloseTo(total, 1);

    await page.reload();
    await expect(page.getByRole('button', { name: 'Probability, 1 selected' })).toBeVisible();
    await expect(figure('Quantity')).toHaveText(String(qty));
  });
});
