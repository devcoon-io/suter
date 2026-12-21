import { test, expect } from '../../src/fixtures';
import { loginRole, sessionFor } from '../../src/auth';
import { Api } from '../../src/api';
import { BASE_URL, TOKEN_KEY } from '../../src/env';

const ROLE = 'head_of_sales';
// The picker shows full language names.
const NAME: Record<string, string> = { en: 'English', de: 'Deutsch', fr: 'Français' };
const languageSelect = 'mat-select[formcontrolname="preferredLanguage"]';

test.describe('my account (UI)', () => {
  test('a language change is kept after logging in again', { annotation: { type: 'description', description: 'Signs in as the head of sales test account and opens My Account. Changes the language to German (or to French if it already was German) and clicks Update. Passes when the form switches to the new language, and after logging in again in a fresh browser the new language is still selected (in German the menu shows "Kunden"). The old language is restored afterwards.' } }, async ({ page, browser, openAs, as, cleanup }) => {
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
      await page.getByRole('option', { name: NAME[target], exact: true }).click();
      const saved = page.waitForResponse((r) => r.url().endsWith('/api/user') && r.request().method() === 'PUT');
      await page.getByRole('button', { name: 'update', exact: true }).click();
      expect((await saved).status()).toBe(200);
      // The field label is translated too, so it no longer reads "Language".
      await expect(page.getByRole('combobox', { name: new RegExp(`^(?!Language ).+ ${NAME[target]}$`) })).toBeVisible();
    });

    await test.step('log in again in a clean browser: the UI is still in the new language', async () => {
      const fresh = await loginRole(ROLE);
      expect(fresh.status).toBe('ok');
      const ctx = await browser.newContext({ baseURL: BASE_URL });
      try {
        await ctx.addInitScript(([k, t]) => window.localStorage.setItem(k, t), [TOKEN_KEY, fresh.token!] as const);
        const p = await ctx.newPage();
        await p.goto(`${BASE_URL}/myAccount`);
        await expect(p.locator(languageSelect)).toContainText(NAME[target]);
        await expect(p.getByRole('combobox', { name: new RegExp(`^(?!Language ).+ ${NAME[target]}$`) })).toBeVisible();
        if (target === 'de') {
          await expect(p.locator('.nav-scroll-wrapper ul.menu-list > li > a > span').getByText('Kunden', { exact: true })).toBeVisible();
        }
      } finally {
        await ctx.close();
      }
    });
  });
});
