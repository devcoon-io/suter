import { test, expect } from '../../src/fixtures';
import { createProject, deleteProject, getProject } from '../../src/data/projects';
import { createNote, deliver, freeDevices, freeHeaters, periods, planHeater, returnDevices, unplan } from '../../src/data/devices';

for (const field of ['coolers', 'dehumidifications'] as const) {
  test.describe(`${field} on projects`, () => {
    test(`delivering and returning ${field} opens and closes the period`, async ({ tenant, uniq, cleanup }, info) => {
      const api = await tenant('SET');
      const p = await createProject(api, { subName: uniq('Equip'), state: 'active' });
      cleanup('delete project', () => deleteProject(api, p));
      const [device] = await freeDevices(api, field, info.parallelIndex, 1);
      expect(device, `a free ${field} item in SET`).toBeTruthy();

      const out = await deliver(api, p, field, [device]);
      let returned = false;
      cleanup('undo delivery', () => (returned ? Promise.resolve() : api.delete(`materialList/${out._id}/log`)));
      expect(out.approval).toBe('approved');
      expect((await getProject(api, p._id)).materialList?.[field]).toHaveLength(1);
      const open = (await periods(api, field, device._id)).filter((x) => x.project._id === p._id);
      expect(open).toHaveLength(1);
      expect(open[0].to).toBeNull();

      const back = await returnDevices(api, p, field, [device]);
      returned = true;
      expect(back.approval).toBe('approved');
      const closed = (await periods(api, field, device._id)).filter((x) => x.project._id === p._id);
      expect(closed).toHaveLength(1);
      expect(closed[0].to).toBeTruthy();
      expect((await getProject(api, p._id)).materialList?.[field] ?? []).toHaveLength(0);
    });

    test(`${field} on one project cannot be delivered to another`, async ({ tenant, uniq, cleanup }, info) => {
      const api = await tenant('SET');
      const a = await createProject(api, { subName: uniq('Equip'), state: 'active' });
      cleanup('delete project A', () => deleteProject(api, a));
      const b = await createProject(api, { subName: uniq('Equip'), state: 'active' });
      cleanup('delete project B', () => deleteProject(api, b));
      const [device] = await freeDevices(api, field, info.parallelIndex + 8, 1);

      const note = await deliver(api, a, field, [device]);
      cleanup('undo delivery', () => api.delete(`materialList/${note._id}/log`));

      const second = await createNote(api, b, 'deliveries', field, [device]);
      expect(second.status).toBe(409);
      expect(second.json.code).toBe('DEVICE_ON_OTHER_PROJECT');
    });
  });
}

test.describe('utilization', () => {
  test('a heater planned on an active project counts as used in its group', async ({ tenant, companies, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const groups = await api.must<any>('GET', `utilizationEquipmentsGroup?companies=${companies.find((c) => c.alias.toUpperCase() === 'SET')!._id}&category=air`);
    const tracked = new Set((groups.air ?? []).map((g: any) => String(g._id)));
    const [heater] = await freeHeaters(api, info.parallelIndex, 1, (h) => tracked.has(String(h.heaterGroup?._id ?? h.heaterGroup)));
    expect(heater, 'a free warm-air heater in a utilization group').toBeTruthy();
    const p = await createProject(api, { subName: uniq('Util'), state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));
    const obj = await planHeater(api, p, heater);
    cleanup('unplan', () => unplan(api, p));

    const company = companies.find((c) => c.alias.toUpperCase() === 'SET')!._id;
    const day = (d: string) => d.slice(0, 10);
    const r = await api.must<any>('GET', `utilization?startDate=${day(obj.startDate)}&startTime=00:00&endDate=${day(obj.endDate)}&companies=${company}`);
    const group = (r.active ?? []).find((g: any) => String(g._id) === String(heater.heaterGroup?._id ?? heater.heaterGroup));
    expect(group, 'heater group under active').toBeTruthy();
    const mine = group.devices.filter((d: any) => String(d.projId) === p._id);
    expect(mine).toEqual([expect.objectContaining({ name: heater.serial, count: 1 })]);
    for (const k of ['prepared', 'ordered', 'offered'])
      expect(JSON.stringify(r[k] ?? []), `not under ${k}`).not.toContain(p._id);
  });
});
