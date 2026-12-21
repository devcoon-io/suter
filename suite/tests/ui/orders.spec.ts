import { test, expect } from '../../src/fixtures';
import { createProject, deleteProject } from '../../src/data/projects';

// Silo refill order. Created over the API with no supplier, because a supplier gets a mail.
test.describe('orders (UI)', () => {
  test('silo order is found, confirmed and removed @smoke', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET. A silo refill order of 5 t is set up for a new test project (no supplier, so no e-mail). Opens Projects > Orders and searches the order number: the order and its silo serial number are listed. Opens the order, confirms it, then deletes it. Passes when the order becomes confirmed, is gone after deleting, and nothing else was saved.' } }, async ({ tenant, openAs, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const project = await createProject(api, { subName: uniq('Order') });
    cleanup('project', () => deleteProject(api, project));
    const silos = await api.must<any[]>('GET', 'silos');
    // Order numbers are serial + time to the second, so parallel workers use different silos.
    const withSerial = silos.filter((s) => s.serial);
    const silo = withSerial[info.parallelIndex % withSerial.length];
    const order = await api.must<any>('POST', 'order', {
      silo: { _id: silo._id, serial: silo.serial },
      project: project._id,
      amountOfTons: 5,
      plannedDeliveryAt: new Date(Date.now() + 7 * 864e5),
    });
    cleanup('order', () => api.call('DELETE', `order/${order._id}`));

    const page = await openAs('super_user', '/projects/orders', { tenant: 'SET' });
    const writes: string[] = [];
    page.on('request', (r) => { if (r.method() !== 'GET' && r.url().includes('/api/')) writes.push(`${r.method()} ${new URL(r.url()).pathname}`); });

    await page.getByRole('textbox', { name: 'Search' }).fill(order.number);
    const link = page.getByRole('link', { name: order.number });
    await expect(link).toBeVisible();
    await expect(page.getByRole('link', { name: silo.serial, exact: true }).first()).toBeVisible();
    await link.click();

    await expect(page.getByRole('heading', { level: 2 })).toContainText(order.number);
    const confirmed = page.waitForResponse((r) => r.request().method() === 'PUT' && r.url().includes('/api/order'));
    await page.getByRole('button', { name: /^confirm$/i }).click();
    expect((await (await confirmed).json()).status).toBe('confirmed');

    await page.goto(`/projects/orders/order/update/${order._id}`);
    const removed = page.waitForResponse((r) => r.request().method() === 'DELETE' && r.url().includes(`/api/order/${order._id}`));
    await expect(page.getByRole('heading', { level: 2 })).toContainText(order.number);
    const dialog = page.getByRole('dialog');
    await expect(async () => {
      await page.locator('button[color="warn"]').filter({ hasText: 'clear' }).click();
      await expect(dialog).toBeVisible({ timeout: 2_000 });
    }).toPass({ timeout: 15_000 });
    await dialog.getByRole('button', { name: /^(ok|yes)$/i }).click();
    expect((await removed).ok()).toBe(true);
    expect((await api.get(`order?id=${order._id}`)).json).toBeFalsy();
    expect(writes).toEqual(['PUT /api/order', `DELETE /api/order/${order._id}`]);
  });
});
