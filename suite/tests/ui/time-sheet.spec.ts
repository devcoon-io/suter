import { test, expect } from '../../src/fixtures';
import { createProject, deleteProject } from '../../src/data/projects';
import { bookableEmployee, createTimeSheet, deleteTimeSheet } from '../../src/data/timeSheets';
import { ProjectPage, dmy } from '../../src/ui/project';

test.describe('time sheet (UI)', () => {
  test('add a work record from the dialog @smoke', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET with a new active project and opens its Time sheet tab. Adds a record for a bookable employee (work time and work time total are prefilled as 11:00), picks a price list and saves. Passes when the record is listed with the employee and today\'s date.' } }, async ({ tenant, openAs, uniq, cleanup }) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('Time sheet add'), state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));
    const employee = await bookableEmployee(api);
    const sheetIds: string[] = [];
    cleanup('delete time sheets', async () => { for (const id of sheetIds) await deleteTimeSheet(api, id); });

    const page = await openAs('super_user', `/projects/kanbanBoard/${p._id}`, { tenant: 'SET' });
    const pp = await new ProjectPage(page, p._id).open(p.name);
    await pp.tab('Time sheet').click();
    await pp.iconButton(page.locator('app-project-time-sheet mat-toolbar'), 'add').click();
    const dlg = pp.dialog('Add New Record');
    const who = dlg.getByRole('combobox', { name: 'Project manager' });
    // Multi-select: the pick only counts after Apply (Escape throws it away).
    await who.click();
    const picker = page.getByRole('listbox', { name: 'Project manager' });
    await picker.getByRole('textbox', { name: 'Search' }).fill(employee.realName);
    await picker.getByRole('option', { name: employee.realName, exact: true }).click();
    await page.getByRole('button', { name: 'Apply' }).click();
    await expect(who).toContainText(employee.realName);
    await expect(dlg.getByRole('textbox', { name: 'Work time', exact: true })).toHaveValue('11:00');
    await expect(dlg.getByRole('textbox', { name: 'Work time total' })).toHaveValue('11:00');
    await dlg.getByRole('combobox', { name: 'Price list' }).click();
    await page.getByRole('listbox').getByRole('option').first().click();
    const created = await pp.clickAndWait(dlg.getByRole('button', { name: 'save', exact: true }), /\/api\/timeSheet$/);
    sheetIds.push((await created.json())._id);
    const row = page.locator('app-project-time-sheet').getByRole('row').filter({ hasText: employee.realName });
    await expect(row).toContainText(dmy(new Date()));
  });

  test('approve a work record @smoke', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET with a new active project that has an open 11:00-hour work record for today. On the Time sheet tab the record shows as not done; opening it and clicking Confirm marks it done. Passes when the row shows as done and the saved record is approved.' } }, async ({ tenant, openAs, uniq, cleanup }) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('Time sheet approve'), state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));
    const employee = await bookableEmployee(api);
    const sheet = await createTimeSheet(api, p, employee._id);
    cleanup('delete time sheet', () => deleteTimeSheet(api, sheet._id));

    const page = await openAs('super_user', `/projects/kanbanBoard/${p._id}`, { tenant: 'SET' });
    const pp = await new ProjectPage(page, p._id).open(p.name);
    await pp.tab('Time sheet').click();
    const row = page.locator('app-project-time-sheet').getByRole('row').filter({ hasText: employee.realName });
    await expect(row).toContainText('11:00');
    await expect(row).not.toHaveClass(/row-done/);
    await row.getByRole('link', { name: dmy(new Date()) }).click();
    await pp.clickAndWait(pp.dialog('View Record').getByRole('button', { name: 'Confirm' }), /timeSheetApproval\//, 'PUT');
    await expect(row).toHaveClass(/row-done/);
    const [saved] = (await api.must<any[]>('GET', `timeSheetsForProject/${p._id}`)).filter((t) => t._id === sheet._id);
    expect(saved?.approval).toBe('done');
  });
});
