import { request } from '@playwright/test';
import { test, expect } from '../../src/fixtures';
import { loadSessions } from '../../src/auth';
import { API_URL, BASE_URL, ROLES, TENANTS, credentials } from '../../src/env';

test.describe('L0 health @smoke', () => {
  test('staging app and API answer', { annotation: { type: 'description', description: 'The staging login page must load the app, and the server must refuse a request from someone who is not logged in (401).' } }, async () => {
    const ctx = await request.newContext();
    const app = await ctx.get(BASE_URL + '/login');
    expect(app.status(), 'GET /login').toBe(200);
    expect(await app.text()).toContain('<app-root');

    const api = await ctx.get(`${API_URL}/company`, { failOnStatusCode: false });
    expect(api.status(), 'unauthenticated GET /api/company is refused').toBe(401);
    await ctx.dispose();
  });

  for (const role of ROLES) {
    test(`${role} can log in and use the API`, { annotation: { type: 'description', description: `The ${role} login from the test settings must have signed in before the run. With that session the server must answer a ping and return the company details with the app version marker, and the session must belong to the ${role} user.` } }, async ({ as }) => {
      const s = loadSessions().find((x) => x.role === role)!;
      expect(s.status, `${role}: ${s.detail ?? ''}`).toBe('ok');

      const api = await as(role);
      const ping = await api.get('ping');
      expect(ping.status, 'GET /api/ping').toBe(200);
      const company = await api.get('company');
      expect(company.status, 'GET /api/company').toBe(200);
      expect(company.headers['version-hash'], 'API sends Version-Hash').toBeTruthy();
      expect(api.claims.username?.toLowerCase()).toBe(credentials(role).username.toLowerCase());
    });
  }

  test('super_user reaches every QA tenant', { annotation: { type: 'description', description: 'The super user must be a super admin, every QA tenant (SET, SUR, SUD, HAG, HKU, E4R, EBR) must be in the company list, and switching into each one must give a session for that company whose company details load.' } }, async ({ as, companies, tenant }) => {
    const su = await as('super_user');
    expect(su.claims.isSuperAdmin).toBe(true);
    for (const alias of TENANTS) {
      const c = companies.find((x) => x.alias?.toUpperCase() === alias);
      expect(c, `${alias} in GET /api/companies`).toBeTruthy();
      const t = await tenant(alias);
      expect(t.claims.companyId, `${alias} token`).toBe(c!._id);
      const projects = await t.get('company');
      expect(projects.status, `${alias} GET /api/company`).toBe(200);
    }
  });
});

test.describe('L0 UI boot @smoke', () => {
  test('login form signs super_user in', { annotation: { type: 'description', description: 'Opens the login page and signs in as the super user with the stored test login. The sign in must succeed and the app must move past the login, session expired and two-step verification pages.' } }, async ({ page }) => {
    const { username, password } = credentials('super_user');
    await page.goto('/login');
    await page.locator('input[formcontrolname="username"]').fill(username);
    await page.locator('input[formcontrolname="password"]').fill(password);
    const login = page.waitForResponse((r) => r.url().endsWith('/api/login') && r.request().method() === 'POST');
    await page.getByRole('button', { name: /log ?in/i }).click();
    expect((await login).status()).toBe(200);
    await expect(page).not.toHaveURL(/\/(login|expires|twoStepVerification)/);
  });

  test('dashboard boots with a stored session', { annotation: { type: 'description', description: 'Opens the dashboard as an already signed-in super user. The dashboard must load with the tenant switcher visible and no script errors once the page has finished loading.' } }, async ({ openAs, page }) => {
    const errors: string[] = [];
    page.on('pageerror', (e) => errors.push(e.message));
    await openAs('super_user', '/dashboard');
    await expect(page).toHaveURL(/\/dashboard/);
    await expect(page.locator('button.tenant-switcher').first()).toBeVisible();
    await page.waitForLoadState('networkidle');
    expect(errors, 'uncaught page errors').toEqual([]);
  });
});
