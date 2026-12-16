import { test, expect } from '../src/fixtures';

const pages = ['/dashboard', '/projects', '/kanbanBoard', '/customers', '/utilization', '/billingDashboard', '/devices', '/statistics'];
for (let i = 0; i < 16; i++) {
  test(`boot ${i}`, async ({ openAs, page }) => {
    await openAs('super_user', pages[i % pages.length]);
    await page.waitForLoadState('networkidle');
    await expect(page.locator('button.tenant-switcher').first()).toBeVisible();
  });
}
