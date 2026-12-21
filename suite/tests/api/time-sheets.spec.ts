import { test, expect } from '../../src/fixtures';
import { createProject, deleteProject } from '../../src/data/projects';
import { bookableEmployee, createTimeSheet, deleteTimeSheet } from '../../src/data/timeSheets';

test.describe('time sheets', () => {
  test('hours cannot be booked for an employee without an Abacus id', { annotation: { type: 'description', description: 'In SET, booking 1 hour on a new active test project for an active employee who has no Abacus id must be refused with an error that names the employee, and no time sheet may be saved. Skipped if staging has no such employee.' } }, async ({ tenant, uniq, cleanup }) => {
    const api = await tenant('SET');
    const staff = await api.must<any[]>('GET', 'employeeUsersAvailableCompany');
    const noId = staff.find((u) => u.active && !u.abacusId);
    test.skip(!noId, 'no active SET employee without an Abacus id on staging');

    const p = await createProject(api, { subName: uniq('Time sheet'), state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));

    const r = await api.post('timeSheet', { project: p._id, date: new Date().toISOString(), employees: [noId._id], workTime: 3_600_000 });
    if (r.ok) cleanup('delete stray record', () => deleteTimeSheet(api, r.json._id));
    expect(r.status).toBe(400);
    expect(r.json.code).toBe('employeesWithoutAbacusId');
    expect(r.json.message).toContain(noId.realName || noId.username);
    expect(await api.must<any[]>('GET', `timeSheetsForProject/${p._id}`)).toHaveLength(0);
  });

  test('editing a record to add an employee without an Abacus id is refused', { annotation: { type: 'description', description: 'A time sheet is booked for a normal employee on a new active test project in SET. Editing it to add an employee who has no Abacus id must be refused with the same error, and the saved sheet must still list only the original employee. Skipped if staging has no such employee.' } }, async ({ tenant, uniq, cleanup }) => {
    const api = await tenant('SET');
    const staff = await api.must<any[]>('GET', 'employeeUsersAvailableCompany');
    const noId = staff.find((u) => u.active && !u.abacusId);
    test.skip(!noId, 'no active SET employee without an Abacus id on staging');

    const p = await createProject(api, { subName: uniq('Time sheet'), state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));
    const ok = await bookableEmployee(api);
    const sheet = await createTimeSheet(api, p, ok._id);
    cleanup('delete record', () => deleteTimeSheet(api, sheet._id));

    const r = await api.put('timeSheet', { _id: sheet._id, employees: [ok._id, noId._id] });
    expect(r.status).toBe(400);
    expect(r.json.code).toBe('employeesWithoutAbacusId');
    const [saved] = (await api.must<any[]>('GET', `timeSheetsForProject/${p._id}`)).filter((t) => t._id === sheet._id);
    expect(saved.employees.map((e: any) => e._id ?? e)).toEqual([ok._id]);
  });
});
