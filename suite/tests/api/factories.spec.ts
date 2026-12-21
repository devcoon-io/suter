import { test, expect } from '../../src/fixtures';
import { createProject, deleteProject, getProject, moveTo, setState } from '../../src/data/projects';
import { deliver, freeHeaters, periods, undoDelivery } from '../../src/data/devices';

// Checks the data factories themselves, so every later test can trust them.
test.describe('data factories', () => {
  test('project walks offered -> active and is deleted afterwards @smoke', { annotation: { type: 'description', description: 'Checks the test data setup itself. A new test project in SET must start as offered with exactly one offer, and after stepping it forward it must be active when read back.' } }, async ({ tenant, uniq, cleanup }) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('Factory') });
    cleanup('delete project', () => deleteProject(api, p));
    expect(p.state).toBe('offered');
    expect((await api.must<any[]>('GET', `proposalsByProject?id=${p._id}`)).length).toBe(1);

    const active = await moveTo(api, p, 'active');
    expect(active.state).toBe('active');
    expect((await getProject(api, p._id)).state).toBe('active');
  });

  test('heater delivery opens a period and blocks setting the project back @smoke', { annotation: { type: 'description', description: 'Checks the test data setup itself. A free heater is delivered to a new active test project in SET: the delivery must be approved and the heater must have exactly one open rental period, on this project. Setting the project back to prepared must be refused while the heater is on site, and after the delivery is undone the open period must be gone.' } }, async ({ tenant, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('Factory'), state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));

    const [heater] = await freeHeaters(api, info.parallelIndex, 1);
    expect(heater, 'a heater with no open period in SET').toBeTruthy();
    const note = await deliver(api, p, 'heaters', [heater]);
    let undone = false;
    cleanup('undo delivery', () => (undone ? Promise.resolve() : undoDelivery(api, note)));
    expect(note.approval).toBe('approved');

    const open = (await periods(api, 'heaters', heater._id)).filter((x) => !x.to);
    expect(open.map((x) => x.project._id)).toEqual([p._id]);

    const back = await setState(api, p, 'prepared');
    expect(back.status).toBe(409);
    expect((back.json as any).code).toBe('PROJECT_HAS_EQUIPMENT');

    await undoDelivery(api, note);
    undone = true;
    expect((await periods(api, 'heaters', heater._id)).some((x) => !x.to && x.project._id === p._id)).toBe(false);
  });
});
