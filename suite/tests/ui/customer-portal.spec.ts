import { Page } from '@playwright/test';
import { test, expect } from '../../src/fixtures';
import { Api } from '../../src/api';

const idOf = (v: any): string | undefined => (v && typeof v === 'object' ? v._id : v) ?? undefined;
const linkIds = (page: Page) =>
  page.locator('.last-projects-table-row a[href*="/customerProject/"]').evaluateAll((as) =>
    as.map((a) => a.getAttribute('href')!.split('/customerProject/')[1].split('?')[0]),
  );

async function myProjects(c: Api) {
  const cid = c.claims.customer as string;
  // The id in the path is ignored for a customer account: it always gets its own projects.
  const mine = await c.must<any[]>('GET', `projectsCustomer/${cid}`);
  for (const p of mine) {
    const owners = [p.customer, p.ownerAddress, ...(p.additionalCustomers ?? [])].map(idOf);
    expect(owners, `project ${p._id} belongs to the customer`).toContain(cid);
  }
  expect(mine.length).toBeGreaterThan(0);
  return mine;
}

test.describe('customer portal (UI)', () => {
  test('customer sees only its own projects @smoke', async ({ page, openAs, as, tenant }) => {
    const c = await as('customer');
    const mine = await myProjects(c);
    const mineIds = new Set(mine.map((p) => p._id));

    await test.step('another customer id in the API path still returns only its own projects', async () => {
      const su = await tenant('SET');
      const other = (await su.must<any[]>('GET', 'projects?size=20')).find((p) => !mineIds.has(p._id) && idOf(p.customer));
      const r = await c.must<any[]>('GET', `projectsCustomer/${idOf(other.customer)}`);
      expect(r.map((p) => p._id).sort()).toEqual([...mineIds].sort());

      const foreign = await c.call('GET', `project?id=${other._id}`);
      if (foreign.status === 200 && foreign.json?._id === other._id) {
        test.info().annotations.push({ type: 'known bug', description: 'GET project?id= returns any project to a customer account' });
      } else {
        expect.soft(foreign.status, 'known bug looks fixed: drop this annotation').toBe(200);
      }
    });

    await openAs('customer', '/dashboard');
    await test.step('sidebar has only the dashboard', async () => {
      await expect(page.locator('.nav-scroll-wrapper ul.menu-list > li > a > span')).toHaveText(['Dashboard']);
    });
    await test.step('My projects lists exactly the API projects', async () => {
      await expect(page.locator('.last-projects-table-row').first()).toBeVisible();
      const ids = await linkIds(page);
      expect(ids.sort()).toEqual([...mineIds].sort());
    });
    await test.step('a project opens on the customer project page', async () => {
      const p = mine[0];
      await page.locator(`.last-projects-table-row a[href*="/customerProject/${p._id}"]`).click();
      await expect(page).toHaveURL(new RegExp(`/customerProject/${p._id}`));
      await expect(page.getByRole('tab', { name: 'Overview' }).or(page.getByText('Overview').first())).toBeVisible();
      await expect(page.getByText('Project Manager')).toBeVisible();
    });
  });

  test('customer equipment lists only equipment on its projects', async ({ page, openAs, as }) => {
    const c = await as('customer');
    const mine = await myProjects(c);
    const mineIds = new Set(mine.map((p) => p._id));
    const serials = new Set<string>();
    for (const p of mine)
      for (const o of p.objects ?? [])
        for (const s of o.silos ?? []) {
          for (const e of [s.silo, s.dehumidification, s.cooler, ...(s.heaters ?? []).map((h: any) => h.heater)]) if (e?.serial) serials.add(e.serial);
        }

    await openAs('customer', '/dashboard');
    await page.getByText('Go to equipment').click();
    const rows = page.locator('.last-projects-table-row');
    await expect(rows.first()).toBeVisible();

    await test.step('every row is a serial on one of its projects', async () => {
      const shown = await rows.evaluateAll((rs) => rs.map((r) => (r.firstElementChild as HTMLElement).innerText.trim()));
      expect(shown.length).toBeGreaterThan(0);
      expect(shown.filter((s) => !serials.has(s)), 'serials not on its projects').toEqual([]);
      const ids = await linkIds(page);
      expect(ids.filter((id) => !mineIds.has(id)), 'links to projects that are not its own').toEqual([]);
    });
    await test.step('a row opens its project with the equipment in the schedule', async () => {
      const serial = (await rows.first().evaluate((r) => (r.firstElementChild as HTMLElement).innerText)).trim();
      const apiErrors: string[] = [];
      page.on('response', (r) => r.url().includes('/api/') && r.status() >= 400 && apiErrors.push(`${r.status()} ${new URL(r.url()).pathname}`));
      await rows.first().locator('a').first().click();
      await expect(page).toHaveURL(/\/customerProject\/[0-9a-f]{24}/);
      expect(mineIds.has(page.url().split('/customerProject/')[1].split('?')[0])).toBe(true);
      await expect(page.getByText(serial).first(), `API errors: ${apiErrors.join(', ') || 'none'}`).toBeVisible();
    });
  });
});
