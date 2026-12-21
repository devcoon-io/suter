import { test, expect } from '../../src/fixtures';
import { createProject, deleteProject } from '../../src/data/projects';
import { deliveries, freeHeaters, periods, planHeater, undoDelivery, unplan } from '../../src/data/devices';
import { ProjectPage } from '../../src/ui/project';

test.describe('delivery (UI)', () => {
  test('deliver a planned heater, confirm and approve the note, then delete it @smoke', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET with a new active project that has one free heater planned on it. On the Material list tab the user opens the delivery dialog (the heater is listed; Save stays disabled until a responsible person is picked), picks one and saves. Passes when one open delivery note is listed with 1 item, confirming it with a vehicle and then approving it puts the heater on site at the project, and deleting the note removes it and sends the heater back to storage.' } }, async ({ tenant, openAs, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('Delivery UI'), state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));
    const [heater] = await freeHeaters(api, info.parallelIndex, 1);
    // The delivery dialog only offers equipment planned on the project's objects.
    await planHeater(api, p, heater);
    cleanup('unplan', () => unplan(api, p));
    cleanup('undo deliveries left behind', async () => {
      for (const note of await deliveries(api, p)) await undoDelivery(api, note);
    });

    const page = await openAs('super_user', `/projects/kanbanBoard/${p._id}`, { tenant: 'SET' });
    const pp = await new ProjectPage(page, p._id).open(p.name);
    await pp.tab('Material list').click();
    await pp.iconButton(page.locator('body'), 'local_shipping').first().click();

    const dlg = pp.dialog('Material list');
    await expect(dlg).toContainText(heater.serial);
    const save = dlg.getByRole('button', { name: 'save', exact: true });
    await expect(save).toBeDisabled();
    await dlg.getByRole('combobox', { name: 'Responsible' }).click();
    await page.getByRole('listbox', { name: 'Responsible' }).getByRole('option').first().click();
    await expect(save).toBeEnabled();
    await pp.clickAndWait(save, /\/materialListChange$/);
    await expect(dlg).toBeHidden();

    const [note] = await deliveries(api, p);
    expect(note?.state).toBe('deliveries');
    expect(note?.approval).toBe('open');
    // One row per note; it shows counts per equipment type, not serials.
    const row = page.locator('app-project-material-list, body').getByRole('row').filter({ has: page.getByRole('button', { name: 'delete delivery or return' }) });
    await expect(row).toHaveCount(1);
    await expect(row.getByRole('cell').nth(6)).toHaveText('1');

    // Step 1: confirm with a vehicle.
    await row.getByRole('button', { name: 'confirm proposal' }).click();
    const vehicle = pp.dialog('Select vehicle');
    await expect(vehicle).toBeVisible();
    await pp.clickAndWait(vehicle.getByRole('button', { name: 'save', exact: true }), /\/materialListApprove$/);
    await expect.poll(async () => (await deliveries(api, p))[0]?.approval).toBe('done');

    // Step 2: approve. The heater is now on site.
    await pp.clickAndWait(row.getByRole('button', { name: 'approve proposal' }), /\/materialListApprove$/);
    await expect.poll(async () => (await deliveries(api, p))[0]?.approval).toBe('approved');
    const onSite = (await periods(api, 'heaters', heater._id)).find((x) => !x.to);
    expect(onSite?.project._id).toBe(p._id);

    // Delete the note: the heater goes back to storage.
    await row.getByRole('button', { name: 'delete delivery or return' }).click();
    const confirm = pp.dialog('Delete this delivery or return?');
    await pp.clickAndWait(confirm.getByRole('button', { name: 'OK', exact: true }), /\/materialList\/.+\/log/, 'DELETE');
    await expect(row).toHaveCount(0);
    expect(await deliveries(api, p)).toHaveLength(0);
    expect((await periods(api, 'heaters', heater._id)).some((x) => !x.to)).toBe(false);
  });

  test('delivery list ignores Esc and outside clicks and keeps an unsaved draft', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET with a new active project that has one heater planned on it. Opens the delivery dialog on the Material list tab: Esc and a click outside must not close it. After a responsible person is picked the dialog shows "Draft saved at ..."; closing and reopening it asks to continue the unsaved material list, and Continue brings the picked person back, while no delivery has been saved.' } }, async ({ tenant, openAs, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('Delivery UI'), state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));
    const [heater] = await freeHeaters(api, info.parallelIndex, 1);
    await planHeater(api, p, heater);
    cleanup('unplan', () => unplan(api, p));

    const page = await openAs('super_user', `/projects/kanbanBoard/${p._id}`, { tenant: 'SET' });
    const pp = await new ProjectPage(page, p._id).open(p.name);
    await pp.tab('Material list').click();
    const truck = pp.iconButton(page.locator('body'), 'local_shipping').first();
    await truck.click();

    const dlg = pp.dialog('Material list');
    await expect(dlg).toContainText(heater.serial);
    await page.keyboard.press('Escape');
    await page.mouse.click(5, 5);
    await expect(dlg).toBeVisible();

    await dlg.getByRole('combobox', { name: 'Responsible' }).click();
    await page.getByRole('listbox', { name: 'Responsible' }).getByRole('option').first().click();
    await expect(dlg.getByText(/Draft saved at \d\d:\d\d/)).toBeVisible({ timeout: 5000 });
    await dlg.getByRole('button', { name: 'close dialog' }).click();
    await expect(dlg).toBeHidden();

    await truck.click();
    const ask = pp.dialog('Continue your draft?');
    await expect(ask).toContainText('unsaved material list');
    await ask.getByRole('button', { name: 'Continue' }).click();
    await expect(dlg).toBeVisible();
    await expect(dlg.getByRole('combobox', { name: 'Responsible' })).not.toHaveText(/^\s*$/);
    expect(await deliveries(api, p)).toHaveLength(0);
  });
});
