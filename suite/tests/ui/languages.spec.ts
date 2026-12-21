import { test, expect } from '../../src/fixtures';

const menu = {
  de: ['Posteingang', 'Marktplatz', 'Projekte', 'Kunden', 'Statistik', 'Hilfe & Support'],
  fr: ['Boîte de réception', 'Marché', 'Tableau de bord', 'Projets', 'Clients', 'Statistiques', 'Aide et support'],
};
const dashboard = { de: 'Laufende Projekte', fr: 'Projets en cours' };
// A whole line that is a translation key, e.g. "project.graph.title".
const rawKey = /^[a-z][a-zA-Z]*(\.[a-zA-Z]+)+$/;

test.describe('languages (UI)', () => {
  for (const lang of ['de', 'fr'] as const) {
    test(`app renders in ${lang} with no raw translation keys @smoke`, { annotation: { type: 'description', description: `Signs in as super user on tenant SET with the app language set to ${lang === 'de' ? 'German' : 'French'} and opens the dashboard. Passes when the dashboard shows "${dashboard[lang]}", the menu shows ${menu[lang].join(', ')}, and the Dashboard and Customers pages contain no untranslated text keys (like "project.graph.title").` } }, async ({ page, openAs }) => {
      await page.addInitScript((l) => localStorage.setItem('locale', l), lang);
      await openAs('super_user', '/dashboard', { tenant: 'SET' });

      await expect(page.getByText(dashboard[lang], { exact: true })).toBeVisible();
      for (const label of menu[lang]) await expect(page.getByRole('listitem').filter({ hasText: label }).first()).toBeVisible();

      for (const path of ['/dashboard', '/customers']) {
        if (path !== '/dashboard') await page.goto(path);
        await page.waitForLoadState('networkidle', { timeout: 10_000 }).catch(() => {});
        const lines = (await page.locator('body').innerText()).split('\n').map((l) => l.trim());
        expect(lines.filter((l) => rawKey.test(l)), path).toEqual([]);
      }
    });
  }
});
