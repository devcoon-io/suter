import { test, expect } from '../../src/fixtures';
import { createProject, deleteProject } from '../../src/data/projects';
import { daysAgo, equipmentBilling, rentedHeater } from '../../src/data/billing';
import { Api } from '../../src/api';

const ymd = (d: Date) => d.toISOString().slice(0, 10);
const enable = (api: Api, projectId: string, enabled: boolean) =>
  api.put(`rentalSchedule/${projectId}/enabled`, { enabled });
const pause = (api: Api, projectId: string, heaterId: string, from: Date | null, to: Date | null, chargePercent: number | string = 0) =>
  api.post('rentalPause', {
    project: projectId,
    materials: [{ heater: heaterId }],
    startDate: from && ymd(from),
    endDate: to && ymd(to),
    chargePercent,
    comment: 'QA pause',
  });

// Rental stop: the project lead pauses billing for a device that stays on site.
test.describe('rental stop', () => {
  test('can only be switched on for an active project', { annotation: { type: 'description', description: 'On a prepared (not yet active) test project, switching on rental stop must be refused with the "project is not active" message.' } }, async ({ tenant, uniq, cleanup }) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('Rental stop'), state: 'prepared' });
    cleanup('delete project', () => deleteProject(api, p));

    const r = await enable(api, p._id, true);
    expect([r.status, r.json?.message]).toEqual([409, 'rentalPause.errorNotActive']);
  });

  test('pause rules: switched on, dates, percent, device on site, no overlap', { annotation: { type: 'description', description: 'A heater has been on site of an active test project for 10 days. A pause is refused while rental stop is off. With rental stop on, a pause is refused without a device, without a start date, with the end before the start, with a charge over 100 %, or for days before the heater arrived; a valid pause from 6 to 4 days ago is accepted, a second pause overlapping it is refused, and rental stop cannot be switched off while the pause exists.' } }, async ({ tenant, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const { project: p, heater, note } = await rentedHeater(api, uniq('Rental stop'), cleanup, info.parallelIndex);
    cleanup('undo delivery', () => api.delete(`materialList/${note._id}/log`));

    const off = await pause(api, p._id, heater._id, daysAgo(6), daysAgo(4));
    expect([off.status, off.json?.message], 'pause while rental stop is off').toEqual([409, 'rentalPause.errorNotEnabled']);

    expect((await enable(api, p._id, true)).status).toBe(200);
    cleanup('switch rental stop off', () => enable(api, p._id, false));

    const refused = {
      'no device': await api.post('rentalPause', { project: p._id, materials: [], startDate: ymd(daysAgo(6)) }),
      'no start': await pause(api, p._id, heater._id, null, daysAgo(4)),
      'end before start': await pause(api, p._id, heater._id, daysAgo(4), daysAgo(6)),
      'percent over 100': await pause(api, p._id, heater._id, daysAgo(6), daysAgo(4), 150),
      'before delivery': await pause(api, p._id, heater._id, daysAgo(30), daysAgo(20)),
    };
    expect(Object.fromEntries(Object.entries(refused).map(([k, r]) => [k, [r.status, r.json?.message]]))).toEqual({
      'no device': [400, 'rentalPause.errorNoEquipment'],
      'no start': [400, 'rentalPause.errorStartRequired'],
      'end before start': [400, 'rentalPause.errorEndBeforeStart'],
      'percent over 100': [400, 'rentalPause.errorChargePercent'],
      'before delivery': [400, 'rentalPause.errorNotOnSite'],
    });

    const ok = await pause(api, p._id, heater._id, daysAgo(6), daysAgo(4));
    expect(ok.status).toBe(200);
    cleanup('remove pause', () => api.delete(`rentalPause/${ok.json[0]._id}`));

    const overlap = await pause(api, p._id, heater._id, daysAgo(5), daysAgo(3));
    expect([overlap.status, overlap.json?.message]).toEqual([409, 'rentalPause.errorOverlap']);
    const switchOff = await enable(api, p._id, false);
    expect([switchOff.status, switchOff.json?.message], 'switch off with pauses').toEqual([409, 'rentalPause.errorSwitchOffWithPauses']);
  });

  test('paused days are billed at the pause percent @smoke', { annotation: { type: 'description', description: 'A heater was delivered 10 days ago to an active test project at 151 CHF per day, and is paused from 6 to 4 days ago at 50 %. The equipment billing must be 1434.50 CHF (8 full days x 151 CHF plus 3 paused days x 75.50 CHF). After the pause is removed the total must be 1661 CHF (11 days x 151 CHF).' } }, async ({ tenant, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const { project: p, heater, note } = await rentedHeater(api, uniq('Rental stop'), cleanup, info.parallelIndex);
    cleanup('undo delivery', () => api.delete(`materialList/${note._id}/log`));
    expect((await enable(api, p._id, true)).status).toBe(200);
    cleanup('switch rental stop off', () => enable(api, p._id, false));

    const r = await pause(api, p._id, heater._id, daysAgo(6), daysAgo(4), 50);
    expect(r.status).toBe(200);
    const pauseId = r.json[0]._id;
    let removed = false;
    cleanup('remove pause', () => (removed ? Promise.resolve() : api.delete(`rentalPause/${pauseId}`)));

    // 11 days on site, 3 of them paused at 50%: 8 x 151 + 3 x 75.50
    expect((await equipmentBilling(api, p)).total).toBe(8 * 151 + 3 * 75.5);

    expect((await api.delete(`rentalPause/${pauseId}`)).status).toBe(200);
    removed = true;
    expect((await equipmentBilling(api, p)).total).toBe(11 * 151);
  });
});
