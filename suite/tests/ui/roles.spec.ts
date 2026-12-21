import { Page } from '@playwright/test';
import { test, expect } from '../../src/fixtures';
import { sessionFor } from '../../src/auth';
import { ROLES, Role } from '../../src/env';
import { ACCOUNT_ROLE, MENU } from '../../src/roleMatrix';

// Sidebar rows in the order the app draws them, with the menu key that switches each one on.
const SIDEBAR: [string, string][] = [
  ['inbox', 'Inbox'],
  ['marketPlace', 'Marketplace'],
  ['dashboard', 'Dashboard'],
  ['supplier_silos', 'Silos/Tanks'],
  ['supplier_orders', 'Orders'],
  ['supplier_users', 'Users'],
  ['projects', 'Projects'],
  ['constructionBoard', 'Construction Board'],
  ['customers', 'Customers'],
  ['devices', 'Equipment'],
  ['statistics_sales', 'Statistics'],
  ['admin', 'Admin'],
];

// Guarded pages with the menu keys on the way. Only the last one is checked by the
// route guard: parent routes (projects, devices, admin...) have no guard of their own.
const GUARDED: [string, string[]][] = [
  ['/inbox', ['inbox']],
  ['/marketPlace', ['marketPlace']],
  ['/projects/orders', ['projects', 'projects_orders']],
  ['/projects/regions', ['projects', 'projects_regions']],
  ['/customers', ['customers']],
  ['/devices/silos', ['devices', 'devices_silos']],
  ['/statistics/sales', ['statistics', 'statistics_sales']],
  ['/admin/users', ['admin', 'admin_users']],
  ['/supplier/silos', ['supplier', 'supplier_silos']],
  ['/supplier/users', ['supplier', 'supplier_users']],
];


async function sidebar(page: Page) {
  const rows = page.locator('.nav-scroll-wrapper ul.menu-list > li > a > span');
  await expect(rows.first()).toBeVisible();
  return rows.allInnerTexts();
}

async function checkRole(page: Page, openAs: (r: Role, p?: string, o?: { tenant?: 'SET' }) => Promise<Page>, role: Role, roleId: number) {
  const opts = role === 'super_user' ? { tenant: 'SET' as const } : {};
  await openAs(role, '/dashboard', opts);
  await test.step('sidebar shows exactly the menus of the role', async () => {
    const want = SIDEBAR.filter(([key]) => MENU[key].includes(roleId)).map(([, label]) => label);
    expect(await sidebar(page)).toEqual(want);
  });

  const denied = page.getByRole('heading', { name: /644/ });
  for (const [path, keys] of GUARDED) {
    const ok = MENU[keys[keys.length - 1]].includes(roleId);
    if (ok && !keys.every((k) => MENU[k].includes(roleId))) {
      test.info().annotations.push({ type: 'known gap', description: `${path} opens by URL although its menu is hidden for role ${roleId}` });
    }
    await test.step(`${path} ${ok ? 'opens' : 'lands on permission denied'}`, async () => {
      await page.goto(path);
      // Under load the app now and then renders nothing; one reload, and it is recorded.
      const rendered = await page.locator('.nav-scroll-wrapper').or(denied).first().waitFor({ timeout: 15_000 }).then(() => true, () => false);
      if (!rendered) {
        test.info().annotations.push({ type: 'reloaded', description: `${path}: app did not render, reloaded once` });
        await page.reload();
      }
      if (ok) {
        await expect(page.locator('.nav-scroll-wrapper')).toBeVisible();
        await expect(page).not.toHaveURL(/permission-denied/);
        await expect(denied).toHaveCount(0);
      } else {
        await expect(page).toHaveURL(/\/permission-denied$/);
        await expect(denied).toBeVisible();
      }
    });
  }
}

test.describe('roles (UI)', () => {
  for (const role of ROLES) {
    // super_user has no company in its own tenant; in SET it acts as an administrator.
    const roleId = role === 'super_user' ? 2 : ACCOUNT_ROLE[role];
    test(`${role} sees only its menus and is blocked elsewhere @smoke`, { annotation: { type: 'description', description: `Signs in as the ${role.replace(/_/g, ' ')} test account${role === 'super_user' ? ' on tenant SET' : ''}. Passes when the sidebar shows exactly the menus this role should have, and each protected page (inbox, marketplace, orders, sales regions, customers, silos, sales statistics, users, supplier silos, supplier users) either opens or shows the permission denied page, as the role allows. Skipped if the account cannot log in.` } }, async ({ page, openAs }) => {
      const s = sessionFor(role);
      test.skip(s.status !== 'ok', `${role} cannot log in (${s.detail ?? s.status})`);
      await checkRole(page, openAs, role, roleId);
    });
  }
});
