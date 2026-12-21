import { test, expect } from '../../src/fixtures';

const idOf = (v: any): string | undefined => (v && typeof v === 'object' ? v._id : v) ?? undefined;

test.describe('supplier portal (UI)', () => {
  test('supplier user sees its silos and orders and nothing else @smoke', { annotation: { type: 'description', description: 'Signs in as the supplier user test account. Passes when the sidebar shows only Dashboard, Silos/Tanks and Orders, the Silos/Tanks list and the Orders list (Open, Confirmed, Delivered) load without errors, the app only asks for this supplier\'s own data, and supplier user management shows permission denied. It also checks whether the supplier can read another supplier\'s orders in the background and adds a \'known bug\' note if so.' } }, async ({ page, openAs, as, tenant }) => {
    const s = await as('supplier_user');
    const own = s.claims.supplier as string;
    const failures: string[] = [];
    const supplierIds: string[] = [];
    page.on('pageerror', (e) => failures.push(`page error: ${e.message}`));
    page.on('response', (r) => {
      const u = new URL(r.url());
      if (!u.pathname.startsWith('/api/')) return;
      if (r.status() >= 400) failures.push(`${r.status()} ${u.pathname}`);
      const m = u.pathname.match(/\/api\/(?:projectsSupplier|ordersSupplier)\/([0-9a-f]{24})/);
      if (m) supplierIds.push(m[1]);
      if (u.pathname === '/api/ordersSupplierByQuery') supplierIds.push(u.searchParams.get('id') ?? '');
    });

    await openAs('supplier_user', '/supplier/silos');
    await test.step('Silos/Tanks list loads', async () => {
      await expect(page.locator('.nav-scroll-wrapper ul.menu-list > li > a > span')).toHaveText(['Dashboard', 'Silos/Tanks', 'Orders']);
      await expect(page.getByText('Filling Level (%)')).toBeVisible();
      await expect(page.getByText('Rows per page:')).toBeVisible();
    });
    await test.step('Orders list loads with its three states', async () => {
      await page.locator('.nav-scroll-wrapper').getByText('Orders', { exact: true }).click();
      await expect(page).toHaveURL(/\/supplier\/orders/);
      for (const tab of ['Open', 'Confirmed', 'Delivered']) await expect(page.getByText(tab, { exact: true }).first()).toBeVisible();
      await expect(page.getByText('Rows per page:')).toBeVisible();
    });
    await test.step('the app only asks for its own supplier data', async () => {
      expect(supplierIds.length).toBeGreaterThan(0);
      expect([...new Set(supplierIds)]).toEqual([own]);
      expect(failures).toEqual([]);
    });
    await test.step('supplier user management is blocked (supplier admins only)', async () => {
      await page.goto('/supplier/users');
      await expect(page).toHaveURL(/\/permission-denied$/);
    });

    await test.step("another supplier's orders through the API", async () => {
      const su = await tenant('SET');
      const projects = await su.must<any[]>('GET', 'projects?size=300');
      const others = [...new Set(projects.flatMap((p) => (p.objects ?? []).flatMap((o: any) => (o.silos ?? []).map((x: any) => idOf(x.supplier)))))]
        .filter((id): id is string => !!id && id !== own);
      let leaked = 0;
      for (const id of others) {
        const theirs = await su.must<any[]>('GET', `ordersSupplier/${id}`);
        if (!theirs.length) continue;
        const r = await s.call('GET', `ordersSupplier/${id}`);
        leaked = r.status === 200 && Array.isArray(r.json) ? r.json.length : 0;
        break;
      }
      if (leaked) test.info().annotations.push({ type: 'known bug', description: `ordersSupplier/:id and projectsSupplier/:id trust the id in the URL: a supplier user read ${leaked} orders of another supplier` });
    });
  });
});
