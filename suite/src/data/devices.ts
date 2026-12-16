import { Api } from '../api';
import { heaters } from './refs';
import { Project } from './projects';

export type DeviceField = 'heaters' | 'dehumidifications' | 'coolers' | 'peripherals' | 'tools' | 'spareParts';
const REF: Record<DeviceField, string> = {
  heaters: 'heater',
  dehumidifications: 'dehumidification',
  coolers: 'cooler',
  peripherals: 'peripheral',
  tools: 'tool',
  spareParts: 'sparePart',
};
const STOCKED: DeviceField[] = ['peripherals', 'tools', 'spareParts'];
const storageOf = (d: any) => d.storage?._id ?? d.storage;

export interface Period {
  project: { _id: string; name: string };
  from: string;
  to: string | null;
}

export const periods = (api: Api, field: 'heaters' | 'dehumidifications' | 'coolers', id: string) =>
  api.must<Period[]>('GET', `devicePeriods/${field}/${id}`);

/**
 * Heaters with no open period on any project. Each worker starts at its own slice of the free list,
 * so parallel workers do not reach for the same heater.
 */
const WORKERS = Number(process.env.WORKERS ?? 6);
const electric = (h: any) => h.heaterGroup?.energySource === 'electricity';

// Each worker owns every WORKERS-th heater, so parallel tests never share one. Electric heaters
// are few and left out unless asked for; only the Gantt test takes them.
export async function freeHeaters(api: Api, worker = 0, limit = 5, keep: (h: any) => boolean = (h) => !electric(h)): Promise<any[]> {
  const all = (await heaters(api)).filter((h) => h.state === 'active' && !h.isSlave && h.serial).sort((a, b) => (a._id < b._id ? -1 : 1));
  const mine = all.filter((h, i) => keep(h) && (electric(h) || i % WORKERS === worker % WORKERS));
  const held = new Set<string>();
  for (let i = 0; i < mine.length; i += 12) {
    const batch = mine.slice(i, i + 12);
    const res = await Promise.all(batch.map((h) => periods(api, 'heaters', h._id)));
    res.forEach((ps, j) => ps.some((p) => !p.to) && held.add(batch[j]._id));
  }
  return mine.filter((h) => !held.has(h._id)).slice(0, limit);
}

/** Coolers or dehumidifiers with no open period, a different slice per worker. */
export async function freeDevices(api: Api, field: 'coolers' | 'dehumidifications', worker = 0, limit = 1): Promise<any[]> {
  const all = (await api.must<any[]>('GET', field)).filter((d) => d.state === 'active' && d.serial);
  const start = (worker * 3) % Math.max(all.length, 1);
  const free: any[] = [];
  for (const d of [...all.slice(start), ...all.slice(0, start)]) {
    if (!(await periods(api, field, d._id)).some((p) => !p.to)) free.push(d);
    if (free.length === limit) break;
  }
  return free;
}

const ymd = (d = new Date()) => d.toISOString().slice(0, 10);

export interface Delivery {
  _id: string;
  state: 'deliveries' | 'returns';
  approval: 'open' | 'done' | 'approved';
  [k: string]: any;
}

export const deliveries = (api: Api, project: Project) =>
  api.must<Delivery[]>('GET', `materialListLogs?id=${project._id}&date=`);

export interface NoteResult {
  status: number;
  json: any;
  note?: Delivery;
}

/** Delivery or return note (not approved). Answers the API's status, and the new note when it was created. */
export async function createNote(
  api: Api,
  project: Project,
  state: Delivery['state'],
  field: DeviceField,
  devices: any[],
  now = new Date()
): Promise<NoteResult> {
  const before = new Set((await deliveries(api, project)).map((d) => d._id));
  const r = await api.post('materialListChange', {
    projectId: project._id,
    materialList: {
      state,
      employee: api.claims._id,
      date: now,
      movedDate: now,
      billingDate: now,
      silos: [],
      dehumidifications: [],
      coolers: [],
      heaters: [],
      peripherals: [],
      tools: [],
      sales: [],
      spareParts: [],
      [field]: devices.map((d) => ({ [REF[field]]: d._id, quantity: d.qty ?? 1, connection: 1, storage: storageOf(d) })),
      // Returned stock goes back into the note's storage.
      ...(STOCKED.includes(field) && state === 'returns' && { storage: storageOf(devices[0]) }),
    },
  });
  if (!r.ok) return { status: r.status, json: r.json };
  const note = (await deliveries(api, project)).find((d) => !before.has(d._id));
  if (!note) throw new Error(`${state} note for ${project.name} not found after create (${ymd()})`);
  return { status: r.status, json: r.json, note };
}

export const approve = (api: Api, note: Delivery) =>
  api.post('materialListApprove', { materialList: { _id: note._id }, approval: 'approved' });

/** Approved note for devices. The project must be active. Returns the note as stored after approval. */
export async function moveDevices(
  api: Api,
  project: Project,
  state: Delivery['state'],
  field: DeviceField,
  devices: any[],
  date?: Date
) {
  const c = await createNote(api, project, state, field, devices, date);
  if (!c.note) throw new Error(`${state} for ${project.name} -> ${c.status}: ${JSON.stringify(c.json)?.slice(0, 200)}`);
  const a = await approve(api, c.note);
  if (!a.ok) throw new Error(`approve ${state} ${c.note._id} -> ${a.status}: ${JSON.stringify(a.json)?.slice(0, 200)}`);
  return (await deliveries(api, project)).find((d) => d._id === c.note!._id)!;
}

export const deliver = (api: Api, project: Project, field: DeviceField, devices: any[], date?: Date) =>
  moveDevices(api, project, 'deliveries', field, devices, date);

export const returnDevices = (api: Api, project: Project, field: DeviceField, devices: any[], date?: Date) =>
  moveDevices(api, project, 'returns', field, devices, date);

/** Undo an approved delivery: devices go back to their storage, the note is removed. */
export async function undoDelivery(api: Api, note: Delivery, storage?: string) {
  const r = await api.call('DELETE', `materialList/${note._id}/log${storage ? `?storage=${storage}` : ''}`);
  if (!r.ok) throw new Error(`undo delivery ${note._id} -> ${r.status}: ${JSON.stringify(r.json)?.slice(0, 200)}`);
}

/**
 * Plan a heater on the project's first object, as the edit Gantt chart does (no delivery).
 * The whole objects array is sent because the API replaces it.
 */
export async function planHeater(api: Api, project: Project, heater: any) {
  const [obj] = (await api.must<Project>('GET', `project?id=${project._id}`)).objects;
  const { startDate, endDate } = obj;
  const silos = [{ startDate, endDate, heaters: [{ heater: heater._id, startDate, endDate }] }];
  await api.must('PUT', 'project', { _id: project._id, objects: [{ ...obj, silos }] });
  return obj;
}

/** Take everything planned off the project's objects again. */
export async function unplan(api: Api, project: Project) {
  const { objects } = await api.must<Project>('GET', `project?id=${project._id}`);
  await api.must('PUT', 'project', { _id: project._id, objects: objects.map((o: any) => ({ ...o, silos: [] })) });
}
