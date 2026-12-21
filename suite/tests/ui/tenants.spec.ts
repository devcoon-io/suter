import { test, expect } from '../../src/fixtures';
import { TENANTS } from '../../src/env';
import { getProject } from '../../src/data/projects';

// Every tenant: the board loads its own projects with no failing API call.
test.describe('tenant matrix (UI)', () => {
  for (const t of TENANTS) {
    test(`${t} board shows its own projects @smoke`, { annotation: { type: 'description', description: `Signs in as super user on tenant ${t} and opens the projects board. Passes when the tenant switcher shows ${t}, at least one project card is listed, the first card is a ${t} project, and no data request fails and no script error happens.` } }, async ({ page, openAs, tenant, companies }) => {
      const failures: string[] = [];
      page.on('response', (r) => { if (r.url().includes('/api/') && r.status() >= 400) failures.push(`${r.status()} ${r.request().method()} ${new URL(r.url()).pathname}`); });
      page.on('pageerror', (e) => failures.push(`page error: ${e.message}`));
      await openAs('super_user', '/projects/kanbanBoard', { tenant: t });

      const company = companies.find((c) => c.alias?.toUpperCase() === t)!;
      await expect(page.getByRole('button', { name: new RegExp(` ${t}$`) })).toBeVisible();
      const card = page.locator(`a[href*="/projects/kanbanBoard/"][href*="tenant=${t}"]`).first();
      await expect(card).toBeVisible();

      const id = (await card.getAttribute('href'))!.match(/kanbanBoard\/([a-f0-9]{24})/)![1];
      const project = await getProject(await tenant(t), id);
      expect(String(project.companyId)).toBe(company._id);
      expect(failures).toEqual([]);
    });
  }
});
