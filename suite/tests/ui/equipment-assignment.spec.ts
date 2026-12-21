import { test, expect } from '../../src/fixtures';
import { createProject, deleteProject } from '../../src/data/projects';
import { freeHeaters, unplan } from '../../src/data/devices';
import { ProjectPage } from '../../src/ui/project';

test.describe('equipment assignment (UI)', () => {
  test('drag a free heater onto the object in the edit Gantt chart and save @smoke', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET with a new ordered project. Opens the project, edits its details, goes to Devices, searches a free electric heater by serial number and drags it onto object A in the planning chart, then saves. Passes when the heater shows under "Equipments without silo", the save succeeds and the project has the heater planned.' } }, async ({ tenant, openAs, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('Assign UI'), state: 'ordered' });
    cleanup('delete project', () => deleteProject(api, p));
    cleanup('unplan', () => unplan(api, p));
    // Only electric heaters go straight onto an object; pellet heaters need a silo.
    const [heater] = await freeHeaters(api, info.parallelIndex, 1, (h) => h.heaterGroup?.energySource === 'electricity');

    const page = await openAs('super_user', `/projects/kanbanBoard/${p._id}`, { tenant: 'SET' });
    const pp = await new ProjectPage(page, p._id).open(p.name);
    await page.locator('app-project-overview').getByRole('button').filter({ has: page.locator('mat-icon[data-mat-icon-name="icon-edit"]') }).first().click();
    await expect(page.getByText('Editing project details')).toBeVisible();

    const devices = page.waitForResponse((r) => r.url().includes('/projectGanttDevices'));
    await page.getByText('Devices', { exact: true }).click();
    await devices;
    await page.getByPlaceholder('Search devices').fill(heater.serial);
    const card = page.locator('li.device-card').filter({ has: page.locator('.device-serial', { hasText: heater.serial }) });
    await expect(card).toHaveCount(1);
    // Object A's bar (the first bar is the whole project, which takes silos only).
    await card.hover();
    await page.mouse.down();
    const bar = await page.locator('.event-period').nth(1).boundingBox();
    await page.mouse.move(bar!.x + bar!.width / 2, bar!.y + bar!.height / 2, { steps: 10 });
    await expect(page.locator('.event-period').nth(1)).toHaveClass(/drop-target/);
    await page.mouse.up();
    await expect(page.getByText('Equipments without silo', { exact: true })).toBeVisible();

    const put = page.waitForResponse((r) => r.request().method() === 'PUT' && /\/api\/project$/.test(r.url()));
    await pp.clickAndWait(page.getByRole('button', { name: 'save', exact: true }), /\/checkDevicesAvailability/);
    expect((await put).status()).toBeLessThan(400);

    const saved = await api.must<any>('GET', `project?id=${p._id}`);
    const planned = saved.objects.flatMap((o: any) => o.silos.flatMap((s: any) => s.heaters.map((h: any) => h.heater?._id ?? h.heater)));
    expect(planned).toContain(heater._id);
  });
});
