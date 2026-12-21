import { test, expect } from '../../src/fixtures';
import { Api } from '../../src/api';
import { createProject, deleteProject } from '../../src/data/projects';
import { bookableEmployee, createTimeSheet } from '../../src/data/timeSheets';
import { invoiceAll } from '../../src/data/billing';

// An approved time sheet is locked: only super admin, admin and accounting (roles 1, 2, 15) may edit
// or delete it, always with a reason, and every change lands in the edit log. Once invoiced, nobody can.
const H = 3_600_000;
const tomorrow = () => new Date(Date.now() + 86_400_000).toISOString().slice(0, 10);

async function approvedSheet(api: Api, name: string) {
  const p = await createProject(api, { subName: name, state: 'active' });
  const sheet = await createTimeSheet(api, p, (await bookableEmployee(api))._id);
  await api.must('PUT', `timeSheetApproval/${sheet._id}`, {});
  return { p, sheet };
}

const workQuantities = async (api: Api, projectId: string) =>
  (await api.must<any>('GET', `billingWork?id=${projectId}&date=${tomorrow()}`)).invoicingList.records
    .filter((r: any) => r.invoiceType === 1)
    .map((r: any) => r.quantity);

const eightHours = { fromTime: 7 * H, toTime: 15 * H, workTime: 8 * H, workTotalTime: 8 * H };

test.describe('approved time sheets', () => {
  test('only super admin, admin and accounting may edit or delete an approved time sheet', { annotation: { type: 'description', description: 'An 11 hour time sheet (07:00 to 18:00) is approved on an active test project in SET. The project lead, head of operations and key user logins each try to change it to 8 hours and to delete it, and every attempt must be refused as forbidden. The sheet must still be approved with 11 hours and its edit log must stay empty.' } }, async ({ tenant, as, uniq, cleanup }) => {
    const api = await tenant('SET');
    const { p, sheet } = await approvedSheet(api, uniq('TS Roles'));
    cleanup('delete project', () => deleteProject(api, p));

    for (const role of ['project_lead', 'head_of_operations', 'key_user'] as const) {
      const other = await as(role);
      const edit = await other.call('PUT', `timeSheetSuperAdminEdit/${sheet._id}`, { ...eightHours, reason: 'QA' });
      expect(edit.status, `${role} edit`).toBe(403);
      const del = await other.call('DELETE', `timeSheet/${sheet._id}`, { reason: 'QA' });
      expect(del.status, `${role} delete`).toBe(403);
    }
    const stored = await api.must<any>('GET', `timeSheet?id=${sheet._id}`);
    expect([stored.approval, stored.workTime]).toEqual(['done', 11 * H]);
    expect(await api.must<any[]>('GET', `timesheetEditLog?id=${sheet._id}`)).toEqual([]);
  });

  test('a super admin edit changes the billed hours and is logged with its reason', { annotation: { type: 'description', description: 'An approved 11 hour time sheet on an active test project in SET bills 11 hours of work. The super user changes it to 07:00 to 15:00 with a reason: billing must then show 8 hours, and the edit log must hold one entry with that reason, 11 hours before, 8 hours after, and the super user as the editor.' } }, async ({ tenant, uniq, cleanup }) => {
    const api = await tenant('SET');
    const { p, sheet } = await approvedSheet(api, uniq('TS Edit'));
    cleanup('delete project', () => deleteProject(api, p));
    expect(await workQuantities(api, p._id)).toEqual([11]);

    await api.must('PUT', `timeSheetSuperAdminEdit/${sheet._id}`, { ...eightHours, reason: 'QA: left at 15:00' });
    expect(await workQuantities(api, p._id)).toEqual([8]);

    const log = await api.must<any[]>('GET', `timesheetEditLog?id=${sheet._id}`);
    expect(log).toHaveLength(1);
    expect(log[0].reason).toBe('QA: left at 15:00');
    expect([log[0].previous.workTime, log[0].current.workTime]).toEqual([11 * H, 8 * H]);
    expect(log[0].changedBy?._id ?? log[0].changedBy).toBe(api.claims._id);
  });

  test('deleting an approved time sheet needs a reason and is logged', { annotation: { type: 'description', description: 'Deleting an approved time sheet on a test project in SET without a reason, or with a blank reason, must be refused. Deleting it with a reason must succeed, leave no work hours to bill, and list the sheet with that reason among the deleted time sheets of the project.' } }, async ({ tenant, uniq, cleanup }) => {
    const api = await tenant('SET');
    const { p, sheet } = await approvedSheet(api, uniq('TS Delete'));
    cleanup('delete project', () => deleteProject(api, p));

    expect((await api.call('DELETE', `timeSheet/${sheet._id}`, {})).status).toBe(400);
    expect((await api.call('DELETE', `timeSheet/${sheet._id}`, { reason: '  ' })).status).toBe(400);
    await api.must('DELETE', `timeSheet/${sheet._id}`, { reason: 'QA: booked twice' });
    expect(await workQuantities(api, p._id)).toEqual([]);

    const deleted = await api.must<any[]>('GET', `timesheetEditLogDeleted?projectId=${p._id}`);
    expect(deleted.map((l) => [String(l.timesheetId), l.reason])).toEqual([[sheet._id, 'QA: booked twice']]);
  });

  test('an invoiced time sheet can no longer be edited or deleted', { annotation: { type: 'description', description: 'An approved 11 hour time sheet on a test project in SET is invoiced (the work amount must be above 0). Editing it must then be refused with an "already invoiced" message, deleting it must be refused too, and billing must still show 11 hours.' } }, async ({ tenant, uniq, cleanup }) => {
    const api = await tenant('SET');
    const { p, sheet } = await approvedSheet(api, uniq('TS Invoiced'));
    cleanup('delete project', () => deleteProject(api, p));
    const billing = await invoiceAll(api, p);
    expect(billing.priceWork).toBeGreaterThan(0);

    const edit = await api.call('PUT', `timeSheetSuperAdminEdit/${sheet._id}`, { ...eightHours, reason: 'QA' });
    expect([edit.status, edit.json?.message]).toEqual([409, expect.stringMatching(/invoiced/)]);
    const del = await api.call('DELETE', `timeSheet/${sheet._id}`, { reason: 'QA' });
    expect(del.status).toBe(409);
    expect(await workQuantities(api, p._id)).toEqual([11]);
  });
});
