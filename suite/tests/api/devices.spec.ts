import { test, expect } from '../../src/fixtures';
import { createProject, deleteProject, getProject, setState } from '../../src/data/projects';
import { approve, createNote, deliver, deliveries, freeHeaters, periods, planHeater, returnDevices, unplan } from '../../src/data/devices';

test.describe('devices on projects', () => {
  test('a heater on one project cannot be delivered to another', { annotation: { type: 'description', description: 'Two new active test projects are created in SET and a free heater is delivered to the first one. Trying to deliver the same heater to the second project must be refused with the message that the device is on another project, and the second project must have no delivery.' } }, async ({ tenant, uniq, cleanup }, info) => {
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

  test('a delivery is only approved while the project is active', { annotation: { type: 'description', description: 'A new test project in SET is left in the prepared state and a delivery note for a free heater is created. Approving the note must be refused because the project is not active, the note must stay unapproved and the heater must not be booked on the project.' } }, async ({ tenant, uniq, cleanup }, info) => {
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

  test('a delivery cannot be approved twice', { annotation: { type: 'description', description: 'A free heater is delivered to a new active test project in SET and the delivery is approved. Approving the same delivery note a second time must be refused with an already approved message.' } }, async ({ tenant, uniq, cleanup }, info) => {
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

  test('a return closes the heater period and frees the project @smoke', { annotation: { type: 'description', description: 'A free heater is delivered to a new active test project in SET, so the project shows 1 heater on site. After the heater is returned, the return must be approved, the heater rental period on this project must have an end date, the project must show no heaters on site, and the project can be set back to prepared.' } }, async ({ tenant, uniq, cleanup }, info) => {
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

  test('cannot return a heater that is not on site', { annotation: { type: 'description', description: 'A new active test project in SET has no heaters on site. Creating a return note for a free heater must be refused because more would be returned than is on site, and no note may be added to the project.' } }, async ({ tenant, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('Device'), state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));
    const [heater] = await freeHeaters(api, info.parallelIndex, 1);

    const r = await createNote(api, p, 'returns', 'heaters', [heater]);
    expect(r.status).toBe(409);
    expect(r.json.code).toBe('RETURN_EXCEEDS_ON_SITE');
    expect(await deliveries(api, p)).toHaveLength(0);
  });

  test('creating, approving and deleting a delivery note shows in the project activities', { annotation: { type: 'description', description: 'A free heater is delivered to a new active test project in SET and the delivery is then deleted. The project activity history must show the delivery note as created, approved and deleted, each entry by the logged-in user, and the deleted entry must name the heater serial number.' } }, async ({ tenant, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('Device'), state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));
    const [heater] = await freeHeaters(api, info.parallelIndex, 1);

    const note = await deliver(api, p, 'heaters', [heater]);
    let undone = false;
    cleanup('undo delivery', () => (undone ? Promise.resolve() : api.delete(`materialList/${note._id}/log`)));
    await api.must('DELETE', `materialList/${note._id}/log`);
    undone = true;

    const log = (await api.must<any[]>('GET', `projectHistoryStates?id=${p._id}`)).filter((h) => h.group === 'materialList');
    expect(log.map((h) => h.materialListAction)).toEqual(expect.arrayContaining(['created', 'approved', 'deleted']));
    for (const h of log) {
      expect(String(h.materialList)).toBe(note._id);
      expect(h.user?._id ?? h.user).toBe(api.claims._id);
    }
    const deleted = log.find((h) => h.materialListAction === 'deleted');
    expect(JSON.stringify(deleted)).toContain(heater.serial);
  });

  test('board search finds a project by the serial of a planned heater', { annotation: { type: 'description', description: 'A free heater is planned (not delivered) on a new active test project in SET. Searching the active board for the heater serial number must find the project when searching by equipment or by everything, but not when searching by customer.' } }, async ({ tenant, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('Device'), state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));
    const [heater] = await freeHeaters(api, info.parallelIndex, 1);
    await planHeater(api, p, heater);
    cleanup('unplan', () => unplan(api, p));

    const find = async (q: string) =>
      (await api.must<{ projects: any[] }>('GET', `projectsByStateByQuery?state=active&${q}&search=${encodeURIComponent(heater.serial)}`)).projects.map((x) => x._id);
    expect(await find('type=equipment')).toContain(p._id);
    expect(await find('type=')).toContain(p._id);
    expect(await find('type=customer')).not.toContain(p._id);
  });
});
