import { test, expect } from '../../src/fixtures';
import { daysAgo, equipmentBilling, rentedHeater } from '../../src/data/billing';
import { ProjectPage, dmy } from '../../src/ui/project';

test.describe('rental stop (UI)', () => {
  test('switch on, add a 50 % stop for 3 days, see it billed, delete it @smoke', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET with a test project that has one heater on site for 11 days at CHF 151 a day (1\'661.00). Switches on Rental stop management and adds a billable rental stop for the heater from 6 to 4 days ago at 50 % charge (the estimate for 3 days goes from 0.00 to 226.50). Passes when the stop is listed with 3 days and equipment billing drops to 1\'434.50 (8 x 151 + 3 x 75.50), deleting the stop brings it back to 1\'661.00, and switching the feature off hides the Rental stop tab again.' } }, async ({ tenant, openAs, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const { project: p, heater, note } = await rentedHeater(api, uniq('Rental stop UI'), cleanup, info.parallelIndex);
    cleanup('undo delivery', () => api.delete(`materialList/${note._id}/log`));
    cleanup('switch rental stop off', () => api.put(`rentalSchedule/${p._id}/enabled`, { enabled: false }));
    const pauseIds: string[] = [];
    cleanup('remove pauses', async () => {
      for (const id of pauseIds) await api.delete(`rentalPause/${id}`);
    });
    // Pause prices come from the billing template, so build it first.
    expect((await equipmentBilling(api, p)).total).toBe(11 * 151);

    const page = await openAs('super_user', `/projects/kanbanBoard/${p._id}`, { tenant: 'SET' });
    const pp = await new ProjectPage(page, p._id).open(p.name);
    await expect(pp.tab('Rental stop')).toHaveCount(0);
    await pp.clickAndWait(page.getByText('Rental stop management', { exact: true }), /rentalSchedule\/.+\/enabled/, 'PUT');
    await pp.tab('Rental stop').click();

    const add = page.getByRole('button', { name: 'Add rental stop' });
    await expect(add).toBeDisabled();
    await page.locator('.label-row').filter({ hasText: heater.serial }).locator('mat-checkbox').click();
    await add.click();

    const dlg = pp.dialog('Add New Rental Stop');
    const from = dlg.getByRole('textbox', { name: 'From', exact: true });
    const to = dlg.getByRole('textbox', { name: 'To', exact: true });
    // The dialog's auto-focus can land mid-typing and send the text to the wrong date, so refill until both hold.
    await expect(async () => {
      await from.fill(dmy(daysAgo(6)));
      await to.fill(dmy(daysAgo(4)));
      await expect(from).toHaveValue(dmy(daysAgo(6)), { timeout: 1_000 });
      await expect(to).toHaveValue(dmy(daysAgo(4)), { timeout: 1_000 });
    }).toPass({ timeout: 15_000 });
    const billable = dlg.getByRole('checkbox', { name: 'Billable' });
    await expect(dlg.locator('.estimate')).toHaveText(/Estimate for 3 days\s*0\.00/);
    await expect(billable).toBeEnabled();
    await dlg.getByText('Billable', { exact: true }).click();
    await expect(billable).toBeChecked();
    await dlg.getByLabel('Charge (%)').fill('50');
    await expect(dlg.locator('.estimate')).toHaveText(/Estimate for 3 days\s*226\.50/);
    const created = await pp.clickAndWait(dlg.getByRole('button', { name: 'add', exact: true }), 'rentalPause');
    pauseIds.push(...(await created.json()).map((x: any) => x._id));

    const row = page.getByRole('row').filter({ hasText: heater.serial }).filter({ hasText: '50 %' });
    await expect(row).toContainText(dmy(daysAgo(6)));
    await expect(row.getByRole('cell').nth(3)).toHaveText('3');
    // 11 days on site, 3 of them paused at 50%: 8 x 151 + 3 x 75.50
    expect((await equipmentBilling(api, p)).total).toBe(8 * 151 + 3 * 75.5);

    await row.getByRole('button').last().click();
    await pp.clickAndWait(pp.dialog('Delete rental stop').getByRole('button', { name: 'OK' }), /rentalPause\//, 'DELETE');
    await expect(page.getByText('No rental stops yet.')).toBeVisible();
    pauseIds.length = 0;
    expect((await equipmentBilling(api, p)).total).toBe(11 * 151);

    await pp.tab('Overview').click();
    await pp.clickAndWait(page.getByText('Rental stop management', { exact: true }), /rentalSchedule\/.+\/enabled/, 'PUT');
    await expect(pp.tab('Rental stop')).toHaveCount(0);
  });
});
