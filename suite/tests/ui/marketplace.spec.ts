import { test, expect } from '../../src/fixtures';
import { heaters } from '../../src/data/refs';
import { freeHeaters } from '../../src/data/devices';

// A record whose start date has come moves the device to the other tenant, so it starts in
// ~200 days and is deleted in the same test.
test.describe('marketplace (UI)', () => {
  test('planned rental shows on the heater and is deleted @smoke', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET. A planned marketplace rental of a free SET heater to tenant SUR is set up, starting in about 200 days. Opens the heater\'s marketplace page (Rental tab), where the SUR row shows as planned, deletes it and confirms. Passes when the row disappears, the heater has no marketplace rentals left, it still belongs to its own tenant, and nothing else was saved.' } }, async ({ tenant, openAs, companies, cleanup }, info) => {
    const api = await tenant('SET');
    const set = companies.find((c) => c.alias?.toUpperCase() === 'SET')!;
    const sur = companies.find((c) => c.alias?.toUpperCase() === 'SUR')!;
    const pool = await freeHeaters(api, info.parallelIndex, 10, (h) => !h.heaterGroup?.energySource?.startsWith('electric') && ['air', 'water', 'hybrid'].includes(h.heaterClass));
    let heater: any;
    for (const h of pool) {
      if (!(await api.must<any[]>('GET', `marketPlaceHeaterRecords/${h._id}`)).length) { heater = h; break; }
    }
    const day = (n: number) => new Date(Date.now() + n * 864e5);
    const record = await api.must<any>('POST', 'marketPlaceRecord', {
      heater: heater._id, class: heater.heaterClass, owner: heater.owner ?? set._id, company: sur._id, startDate: day(200), endDate: day(230),
    });
    cleanup('marketplace record', () => api.call('DELETE', `marketPlaceRecord/${record._id}`));
    expect(record.state).toBe('planed');

    const page = await openAs('super_user', `/marketPlaceOrder/heater/${heater._id}?navItem=rental`, { tenant: 'SET' });
    const writes: string[] = [];
    page.on('request', (r) => { if (r.method() !== 'GET' && r.url().includes('/api/')) writes.push(`${r.method()} ${new URL(r.url()).pathname}`); });

    const row = page.getByRole('row').filter({ hasText: sur.name });
    await expect(row).toHaveCount(1);
    await expect(row).toContainText(/planed|planned/i);

    const removed = page.waitForResponse((r) => r.request().method() === 'DELETE' && r.url().includes(record._id));
    // Icon buttons: update, then delete.
    await row.getByRole('button').last().click();
    const dialog = page.getByRole('dialog');
    await expect(dialog).toContainText(/remove|delete/i);
    await dialog.getByRole('button', { name: /^(ok|yes)$/i }).click();
    expect((await removed).ok()).toBe(true);
    await expect(row).toHaveCount(0);

    expect(await api.must<any[]>('GET', `marketPlaceHeaterRecords/${heater._id}`)).toEqual([]);
    const after = (await heaters(api)).find((h) => h._id === heater._id);
    expect(after?.companyId).toBe(heater.companyId);
    expect(writes).toEqual([`DELETE /api/marketPlaceRecord/${record._id}`]);
  });
});
