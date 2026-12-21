import { test, expect } from '../../src/fixtures';
import { projectBilling, rentedHeater } from '../../src/data/billing';
import { undoDelivery } from '../../src/data/devices';
import { dmy } from '../../src/ui/project';

// Never clicked: Preparation (emails the reminder list) and Refresh (Abacus sync).
// Projects without billings are in the "initial" phase, invoiced ones move to "recurring".
test.describe('billing dashboard (UI)', () => {
  test('a due project is invoiced from the dashboard and moves to recurring', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET with a test project that has one heater on site for 11 days at CHF 151 a day, marked as prepared for invoicing. On the billing dashboard (Initial) the project row shows Prepared, total costs 1\'661.00, reported 0.00 and accumulated 1\'661.00; the user ticks the row, clicks Invoice and confirms. Passes when one invoice of 1\'661.00 for equipment is saved and nothing else, the project leaves Initial, and under Recurring it shows today\'s date, 1\'661.00 total, 1\'661.00 reported and 0.00 accumulated.' } }, async ({ tenant, openAs, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const name = uniq('Dashboard');
    const { project: p, note } = await rentedHeater(api, name, cleanup, info.parallelIndex);
    cleanup('undo delivery', () => undoDelivery(api, note));
    await api.must('GET', `billingTemplateGenerate?id=${p._id}`);
    // Stands in for "Preparation", which emails the reminder list.
    await api.must('PUT', 'project', { _id: p._id, invoicePrepared: true });
    const billingIds: string[] = [];
    cleanup('delete invoices', async () => { for (const id of billingIds) await api.must('DELETE', `billing/${id}`); });

    const query = (phase: string) => `/projects/billingDashboard?q=${encodeURIComponent(name)}&phase=${phase}`;
    const page = await openAs('super_user', query('initial'), { tenant: 'SET' });
    const writes: string[] = [];
    page.on('request', (r) => { if (r.method() !== 'GET' && r.url().includes('/api/')) writes.push(`${r.method()} ${new URL(r.url()).pathname}`); });

    const row = page.getByRole('row').filter({ hasText: name });
    const cells = row.locator('td');
    // Total costs, Reported, Accumulated match what the API computes for the project.
    const b = await projectBilling(api, p);
    expect([b.totalAll, b.totalBilled, b.totalDelta]).toEqual([1661, 0, 1661]);
    await expect(cells.nth(6)).toHaveText('Prepared');
    await expect(cells.nth(7)).toHaveText("1'661.00");
    await expect(cells.nth(8)).toHaveText('0.00');
    await expect(cells.nth(12)).toHaveText("1'661.00");
    const listed = await api.must<any>('GET', `billingDashboardByQuery?page=1&limit=10&search=${encodeURIComponent(name)}&phase=initial`);
    expect(listed.projects.map((x: any) => [x._id, x.totalAll, x.totalBilled, x.totalDelta])).toEqual([[p._id, 1661, 0, 1661]]);

    await row.locator('mat-checkbox').click();
    await expect(row.locator('mat-checkbox input')).toBeChecked();
    const created = page.waitForResponse((r) => r.request().method() === 'POST' && /\/api\/billing$/.test(r.url()));
    await page.getByRole('button').filter({ has: page.locator('mat-icon', { hasText: /^attach_money$/ }) }).click();
    await page.getByRole('dialog').getByRole('button', { name: /^(OK|Yes)$/ }).click();
    const res = await created;
    expect(res.status()).toBeLessThan(400);
    const billing = await res.json();
    billingIds.push(billing._id);
    expect(billing.priceEquipment).toBe(1661);

    // Gone from "initial" once it has an invoice.
    await expect(row).toHaveCount(0);
    expect(writes).toEqual(['POST /api/billing']);

    await page.goto(query('recurring'));
    await expect(cells.nth(5)).toContainText(dmy(new Date()));
    await expect(cells.nth(7)).toHaveText("1'661.00");
    await expect(cells.nth(8)).toHaveText("1'661.00");
    await expect(cells.nth(12)).toHaveText('0.00');
    await expect(row.locator('mat-checkbox')).toHaveCount(0);
  });
});
