import { test, expect } from '../../src/fixtures';
import { createProject, deleteProject, getProject, setState } from '../../src/data/projects';
import { approve, createNote, deliver, deliveries, freeHeaters, periods, returnDevices } from '../../src/data/devices';

test.describe('devices on projects', () => {
  test('a heater on one project cannot be delivered to another', async ({ tenant, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const a = await createProject(api, { subName: uniq('Device'), state: 'active' });
    cleanup('delete project A', () => deleteProject(api, a));
    const b = await createProject(api, { subName: uniq('Device'), state: 'active' });
    cleanup('delete project B', () => deleteProject(api, b));
    const [heater] = await freeHeaters(api, info.parallelIndex, 1);

    const note = await deliver(api, a, 'heaters', [heater]);
    cleanup('undo delivery', () => api.delete(`materialList/${note._id}/log`));

    const second = await createNote(api, b, 'deliveries', 'heaters', [heater]);
    expect(second.status).toBe(409);
    expect(second.json.code).toBe('DEVICE_ON_OTHER_PROJECT');
    expect(await deliveries(api, b)).toHaveLength(0);
  });

  test('a delivery is only approved while the project is active', async ({ tenant, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('Device'), state: 'prepared' });
    cleanup('delete project', () => deleteProject(api, p));
    const [heater] = await freeHeaters(api, info.parallelIndex, 1);

    const c = await createNote(api, p, 'deliveries', 'heaters', [heater]);
    const r = await approve(api, c.note!);
    expect(r.status).toBe(409);
    expect(r.json).toMatchObject({ code: 'PROJECT_NOT_ACTIVE', state: 'prepared' });
    expect((await deliveries(api, p))[0].approval).not.toBe('approved');
    expect((await periods(api, 'heaters', heater._id)).some((x) => x.project._id === p._id)).toBe(false);
  });

  test('a delivery cannot be approved twice', async ({ tenant, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('Device'), state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));
    const [heater] = await freeHeaters(api, info.parallelIndex, 1);
    const note = await deliver(api, p, 'heaters', [heater]);
    cleanup('undo delivery', () => api.delete(`materialList/${note._id}/log`));

    const again = await approve(api, note);
    expect(again.status).toBe(409);
    expect(again.json.message).toMatch(/already approved/);
  });

  test('a return closes the heater period and frees the project @smoke', async ({ tenant, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('Device'), state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));
    const [heater] = await freeHeaters(api, info.parallelIndex, 1);

    const out = await deliver(api, p, 'heaters', [heater]);
    let returned = false;
    cleanup('undo delivery', () => (returned ? Promise.resolve() : api.delete(`materialList/${out._id}/log`)));
    expect((await getProject(api, p._id)).materialList?.heaters).toHaveLength(1);

    const back = await returnDevices(api, p, 'heaters', [heater]);
    returned = true;
    expect(back.approval).toBe('approved');
    const mine = (await periods(api, 'heaters', heater._id)).filter((x) => x.project._id === p._id);
    expect(mine).toHaveLength(1);
    expect(mine[0].to).toBeTruthy();
    expect((await getProject(api, p._id)).materialList?.heaters ?? []).toHaveLength(0);

    expect((await setState(api, p, 'prepared')).status).toBe(200);
  });

  test('cannot return a heater that is not on site', async ({ tenant, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('Device'), state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));
    const [heater] = await freeHeaters(api, info.parallelIndex, 1);

    const r = await createNote(api, p, 'returns', 'heaters', [heater]);
    expect(r.status).toBe(409);
    expect(r.json.code).toBe('RETURN_EXCEEDS_ON_SITE');
    expect(await deliveries(api, p)).toHaveLength(0);
  });
});
