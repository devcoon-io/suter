import { test, expect } from '../../src/fixtures';
import { Api } from '../../src/api';
import { createProject, deleteProject, getProject } from '../../src/data/projects';
import { createNote, deliveries, Delivery, freeHeaters } from '../../src/data/devices';

// Approval page flow: a new note is open, Confirm sets it to done, Approve books the devices.
// The API can also put a confirmed note back to open (logged as "reopened").
const setApproval = (api: Api, note: Delivery, approval: Delivery['approval']) =>
  api.must<any>('POST', 'materialListApprove', { materialList: { _id: note._id }, approval });

const queue = async (api: Api, name: string) =>
  (await api.must<any>('GET', `materialListLogsByQueryApproval?page=1&limit=20&order=-date&search=${encodeURIComponent(name)}`)).logs;

const ids = (refs: any) => refs?._id ?? refs;

test.describe('material list approval', () => {
  test('a note is confirmed, reopened, edited and approved, and every step is logged', { annotation: { type: 'description', description: 'A delivery note for a free heater is created on a new active test project in SET and appears as open in the material list approval queue. It is confirmed, reopened, its date moved to yesterday, confirmed again and approved; each step must be saved, and once approved it must leave the queue and the heater must be on the project. The project activity history must list created, confirmed, reopened, updated, confirmed, approved in that order, each by the logged-in user and naming the heater serial number.' } }, async ({ tenant, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const name = uniq('Material List');
    const p = await createProject(api, { subName: name, state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));
    const [heater] = await freeHeaters(api, info.parallelIndex, 1);

    const { note } = await createNote(api, p, 'deliveries', 'heaters', [heater]);
    let approved = false;
    cleanup('remove note', () => api.delete(`materialList/${note!._id}${approved ? '/log' : ''}`));
    const approvalOf = async () => (await deliveries(api, p)).find((d) => d._id === note!._id)!.approval;
    const queued = async () => (await queue(api, name)).map((l: any) => [l._id, l.approval]);

    expect(await approvalOf()).toBe('open');
    expect(await queued()).toEqual([[note!._id, 'open']]);

    await setApproval(api, note!, 'done');
    expect(await queued()).toEqual([[note!._id, 'done']]);
    await setApproval(api, note!, 'open');
    expect(await approvalOf()).toBe('open');

    // Edit as the delivery dialog does: the whole note with the moved date changed.
    const stored = (await deliveries(api, p)).find((d) => d._id === note!._id)!;
    const moved = new Date(Date.now() - 86_400_000);
    await api.must('POST', 'materialListUpdate', {
      ...stored,
      employee: ids(stored.employee),
      priceList: ids(stored.priceList),
      heaters: stored.heaters.map((h: any) => ({ ...h, heater: ids(h.heater) })),
      movedDate: moved,
    });
    expect(new Date((await deliveries(api, p)).find((d) => d._id === note!._id)!.movedDate).toDateString()).toBe(moved.toDateString());

    await setApproval(api, note!, 'done');
    await setApproval(api, note!, 'approved');
    approved = true;
    expect(await approvalOf()).toBe('approved');
    expect(await queued()).toEqual([]);
    expect((await getProject(api, p._id)).materialList?.heaters?.map((h: any) => ids(h.heater))).toEqual([heater._id]);

    const log = (await api.must<any[]>('GET', `projectHistoryStates?id=${p._id}`))
      .filter((h) => h.group === 'materialList')
      .sort((a, b) => +new Date(a.timestamp ?? a.createdAt ?? a.date) - +new Date(b.timestamp ?? b.createdAt ?? b.date));
    expect(log.map((h) => h.materialListAction)).toEqual(['created', 'confirmed', 'reopened', 'updated', 'confirmed', 'approved']);
    expect(log.map((h) => h.materialListSnapshot?.approval)).toEqual(['open', 'done', 'open', 'open', 'done', 'approved']);
    for (const h of log) {
      expect(String(h.materialList)).toBe(note!._id);
      expect(h.user?._id ?? h.user).toBe(api.claims._id);
      expect(JSON.stringify(h.materialListSnapshot.items)).toContain(heater.serial);
    }
  });
});
