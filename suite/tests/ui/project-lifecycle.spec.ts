import { test, expect } from '../../src/fixtures';
import { createProject, deleteProject, getProject } from '../../src/data/projects';
import { deliver, freeHeaters, undoDelivery } from '../../src/data/devices';
import { ProjectPage } from '../../src/ui/project';

const ACTIVE_CHECKS = [
  'Date of disassembly defined',
  'Date of billing defined',
  'Photo uploaded with starting operating hours',
  'Reporting of disturbances, operating hours, changes, etc. done',
  'Photo uploaded with ending operating hours',
];

// Offered -> Ordered is never clicked: in the UI it always creates the project in Abacus.
test.describe('project lifecycle (UI)', () => {
  test('ordered project goes Ready, Active, Invoicing through the checklist @smoke', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET with a new Ordered project. Moves it to Ready (the button unlocks after ticking Project created, Equipment assigned, Report filled out and Invoice frequency defined), then to Active, then to Invoicing (after ticking the five closing checks; "All equipment returned" is already ticked). Passes when the saved state after each step is Ready, Active and Invoicing.' } }, async ({ tenant, openAs, uniq, cleanup }) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('Lifecycle'), state: 'ordered' });
    cleanup('delete project', () => deleteProject(api, p));
    const page = await openAs('super_user', `/projects/kanbanBoard/${p._id}`, { tenant: 'SET' });
    const pp = await new ProjectPage(page, p._id).open(p.name);
    await expect(pp.stateChip()).toHaveText('Ordered');

    await pp.stateButton('Ready').click();
    const checklist = pp.dialog('Checklist');
    const ready = checklist.getByRole('button', { name: 'Ready' });
    await expect(ready).toBeDisabled();
    for (const item of ['Project created', 'Equipment assigned', 'Report filled out', 'Invoice frequency defined']) {
      await checklist.getByRole('option', { name: item }).click();
    }
    await pp.clickAndWait(ready, 'projectChangeStateNext');
    await expect(page).toHaveURL(/\/projects\/kanbanBoard(\?|$)/);
    expect((await getProject(api, p._id)).state).toBe('prepared');

    await pp.open(p.name);
    await expect(pp.stateChip()).toHaveText('Ready');
    await pp.stateButton('Active').click();
    await pp.clickAndWait(pp.dialog('Checklist').getByRole('button', { name: 'Active' }), 'projectChangeStateNext');
    expect((await getProject(api, p._id)).state).toBe('active');

    await pp.open(p.name);
    await expect(pp.stateChip()).toHaveText('Active');
    await expect(pp.tab('Material list')).toBeVisible();
    await pp.stateButton('Invoicing').click();
    const closing = pp.dialog('Checklist');
    await expect(closing.getByRole('option', { name: 'All equipment returned' })).toHaveAttribute('aria-selected', 'true');
    for (const item of ACTIVE_CHECKS) await closing.getByRole('option', { name: item }).click();
    await pp.clickAndWait(closing.getByRole('button', { name: 'Invoicing' }), 'projectChangeStateNext');
    expect((await getProject(api, p._id)).state).toBe('postProcessing');
  });

  test('active project with equipment on site cannot go back or to invoicing', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET with a new active project that has one heater delivered to it. Clicking Ready shows "Equipment still associated". In the Invoicing checklist, after ticking the five closing checks, "All equipment returned" stays unticked and the Invoicing button stays disabled. Passes when the project is still Active.' } }, async ({ tenant, openAs, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('Lifecycle'), state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));
    const [heater] = await freeHeaters(api, info.parallelIndex, 1);
    const note = await deliver(api, p, 'heaters', [heater]);
    cleanup('undo delivery', () => undoDelivery(api, note));

    const page = await openAs('super_user', `/projects/kanbanBoard/${p._id}`, { tenant: 'SET' });
    const pp = await new ProjectPage(page, p._id).open(p.name);
    await pp.stateButton('Ready').click();
    await expect(page.getByText('Equipment still associated')).toBeVisible();

    await pp.stateButton('Invoicing').click();
    const checklist = pp.dialog('Checklist');
    for (const item of ACTIVE_CHECKS) await checklist.getByRole('option', { name: item }).click();
    await expect(checklist.getByRole('option', { name: 'All equipment returned' })).toHaveAttribute('aria-selected', 'false');
    await expect(checklist.getByRole('button', { name: 'Invoicing' })).toBeDisabled();
    expect((await getProject(api, p._id)).state).toBe('active');
  });

  test('active project without equipment goes back to Ready after confirming', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET with a new active project that has no equipment. Clicks Ready and confirms with OK. Passes when the app goes back to the projects board and the project is now Ready.' } }, async ({ tenant, openAs, uniq, cleanup }) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('Lifecycle'), state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));
    const page = await openAs('super_user', `/projects/kanbanBoard/${p._id}`, { tenant: 'SET' });
    const pp = await new ProjectPage(page, p._id).open(p.name);

    await pp.stateButton('Ready').click();
    await pp.clickAndWait(page.getByRole('dialog').getByRole('button', { name: 'OK' }), 'projectChangeState');
    await expect(page).toHaveURL(/\/projects\/kanbanBoard(\?|$)/);
    expect((await getProject(api, p._id)).state).toBe('prepared');
  });

  test('ordering a project always uses Abacus: the box is ticked and locked', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET with a new offered project and clicks Ordered: in the checklist the "Use Abacus" box is ticked and cannot be changed. The dialog is closed with Esc without ordering. Passes when the project is still Offered (nothing is sent to Abacus).' } }, async ({ tenant, openAs, uniq, cleanup }) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('Lifecycle') });
    cleanup('delete project', () => deleteProject(api, p));
    const page = await openAs('super_user', `/projects/kanbanBoard/${p._id}`, { tenant: 'SET' });
    const pp = await new ProjectPage(page, p._id).open(p.name);
    await expect(pp.stateChip()).toHaveText('Offered');

    await pp.stateButton('Ordered').click();
    const box = pp.dialog('Checklist').getByRole('checkbox', { name: 'Use Abacus' });
    await expect(box).toBeChecked();
    await expect(box).toBeDisabled();
    await page.keyboard.press('Escape');
    await expect(pp.dialog('Checklist')).toBeHidden();
    expect((await getProject(api, p._id)).state).toBe('offered');
  });

  test('removing an offered project needs a reason and who won it, and Double opening is a reason', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET with a new offered project and clicks Remove. The Remove Project button stays disabled until both a reason ("Double opening" is one of them) and "Won by" are picked. The dialog is then closed without removing. Passes when the project is still Offered.' } }, async ({ tenant, openAs, uniq, cleanup }) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('Lifecycle') });
    cleanup('delete project', () => deleteProject(api, p));
    const page = await openAs('super_user', `/projects/kanbanBoard/${p._id}`, { tenant: 'SET' });
    const pp = await new ProjectPage(page, p._id).open(p.name);

    await pp.iconButton(page.locator('body'), 'clear').first().click();
    const dlg = pp.dialog('Remove Project');
    const remove = dlg.getByRole('button', { name: 'Remove Project' });
    await expect(remove).toBeDisabled();
    await dlg.getByRole('combobox', { name: 'Reason' }).click();
    await page.getByRole('listbox', { name: 'Reason' }).getByRole('option', { name: 'Double opening' }).click();
    await expect(remove).toBeDisabled();
    await dlg.getByRole('combobox', { name: 'Won by' }).click();
    await page.getByRole('listbox', { name: 'Won by' }).getByRole('option').first().click();
    await expect(remove).toBeEnabled();
    await dlg.getByRole('button', { name: 'close dialog' }).click();
    await expect(dlg).toBeHidden();
    expect((await getProject(api, p._id)).state).toBe('offered');
  });
});
