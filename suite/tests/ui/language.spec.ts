import { test, expect } from '../../src/fixtures';
import { loginRole, sessionFor } from '../../src/auth';
import { Api } from '../../src/api';
import { BASE_URL, TOKEN_KEY } from '../../src/env';

const ROLE = 'head_of_sales';
const LABEL: Record<string, string> = { en: 'Preferred language', de: 'Sprache', fr: 'Langue' };
const languageSelect = 'mat-select[formcontrolname="preferredLanguage"]';

test.describe('my account (UI)', () => {
  test('a language change is kept after logging in again', async ({ page, browser, openAs, as, cleanup }) => {
    const api = await as(ROLE);
    const me = await api.must<any>('GET', `user?id=${api.claims._id}`);
    const original = me.preferredLanguage ?? '';
    const target = original === 'de' ? 'fr' : 'de';
    // A fresh context: the cached one can already be disposed when a step times out.
    cleanup('restore language', async () => {
      const a = await Api.create(sessionFor(ROLE).token!);
      try {
        await a.must('PUT', 'user', { ...me, preferredLanguage: original, withoutRole: true });
      } finally {
        await a.dispose();
      }
    });

    await test.step(`switch the language to ${target.toUpperCase()} on My Account`, async () => {
      // The form fills itself from this request; picking earlier gets overwritten.
      const loaded = page.waitForResponse((r) => r.url().includes('/api/user?id=') && r.ok());
      await openAs(ROLE, '/myAccount');
      await loaded;
      await page.locator(languageSelect).click();
      await page.getByRole('option', { name: target.toUpperCase(), exact: true }).click();
      const saved = page.waitForResponse((r) => r.url().endsWith('/api/user') && r.request().method() === 'PUT');
      await page.getByRole('button', { name: 'update', exact: true }).click();
      expect((await saved).status()).toBe(200);
      await expect(page.getByText(LABEL[target], { exact: true })).toBeVisible();
    });

    await test.step('log in again in a clean browser: the UI is still in the new language', async () => {
      const fresh = await loginRole(ROLE);
      expect(fresh.status).toBe('ok');
      const ctx = await browser.newContext({ baseURL: BASE_URL });
      try {
        await ctx.addInitScript(([k, t]) => window.localStorage.setItem(k, t), [TOKEN_KEY, fresh.token!] as const);
        const p = await ctx.newPage();
        await p.goto(`${BASE_URL}/myAccount`);
        await expect(p.locator(languageSelect)).toContainText(target.toUpperCase());
        await expect(p.getByText(LABEL[target], { exact: true })).toBeVisible();
        if (target === 'de') {
          await expect(p.locator('.nav-scroll-wrapper ul.menu-list > li > a > span').getByText('Kunden', { exact: true })).toBeVisible();
        }
      } finally {
        await ctx.close();
      }
    });
  });
});
