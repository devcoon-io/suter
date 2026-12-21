import { test, expect } from '../../src/fixtures';
import { equipmentBilling, rentedHeater } from '../../src/data/billing';
import { undoDelivery } from '../../src/data/devices';
import { ProjectPage } from '../../src/ui/project';

// Never clicked here: "Preparation" (emails the invoicing reminder list), "Approve prepayment" (mail),
// and the dashboard refresh (Abacus sync). Our projects have no abacusId, so an invoice stays in the DB.
test.describe('invoicing (UI)', () => {
  test('rental is billed per day and can be invoiced @smoke', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET with a test project that has one heater on site for 11 days at CHF 151 a day, marked as prepared for invoicing. On the project page the Rental equipment and Total rows show 1\'661.00 not yet billed, 0.00 billed and 1\'661.00 in total; the user clicks Invoice and confirms. Passes when one invoice of 1\'661.00 for equipment is saved and nothing else, and the Rental equipment row then shows 0.00 not yet billed and 1\'661.00 billed.' } }, async ({ tenant, openAs, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const { project: p, note } = await rentedHeater(api, uniq('Invoice UI'), cleanup, info.parallelIndex);
    cleanup('undo delivery', () => undoDelivery(api, note));
    expect((await equipmentBilling(api, p)).total).toBe(11 * 151);
    // Stands in for "Preparation", which emails the reminder list.
    await api.must('PUT', 'project', { _id: p._id, invoicePrepared: true });
    const billingIds: string[] = [];
    cleanup('delete invoices', async () => { for (const id of billingIds) await api.must('DELETE', `billing/${id}`); });

    const page = await openAs('super_user', `/projects/kanbanBoard/${p._id}?navItem=proposal`, { tenant: 'SET' });
    const writes: string[] = [];
    page.on('request', (r) => { if (r.method() !== 'GET' && r.url().includes('/api/')) writes.push(`${r.method()} ${new URL(r.url()).pathname}`); });
    await new ProjectPage(page, p._id).open(p.name);

    const row = (name: string) => page.getByRole('row').filter({ has: page.getByRole('cell', { name, exact: true }) });
    await expect(row('Rental equipment')).toHaveText(/1'661\.00\s*0\.00\s*1'661\.00/);
    await expect(row('Total')).toHaveText(/1'661\.00\s*0\.00\s*1'661\.00/);

    const invoice = page.getByRole('button', { name: 'invoice', exact: true });
    await expect(invoice).toBeEnabled();
    const created = page.waitForResponse((r) => r.request().method() === 'POST' && /\/api\/billing$/.test(r.url()));
    await invoice.click();
    await page.getByRole('dialog').getByRole('button', { name: /^(OK|Yes)$/ }).click();
    const res = await created;
    expect(res.status()).toBeLessThan(400);
    const billing = await res.json();
    billingIds.push(billing._id);
    expect(billing.priceEquipment).toBe(11 * 151);

    // Moves from Accumulated to Billed.
    await expect(row('Rental equipment')).toHaveText(/0\.00\s*1'661\.00\s*1'661\.00/);
    expect(writes).toEqual(['POST /api/billing']);
  });
});
