import { Api } from '../api';
import { createProject, deleteProject, Project } from './projects';
import { deliver, freeHeaters } from './devices';

const daysAgo = (n: number) => {
  const d = new Date();
  d.setUTCDate(d.getUTCDate() - n);
  return d;
};
export { daysAgo };

/**
 * Proposal line that bills a heater's group at a flat daily price (unit day, no tiers, no seasons),
 * so the expected amount is qty x days x price.
 */
const groupOf = (h: any) => h.heaterGroup?._id ?? h.heaterGroup;
const priceGroups = async (api: Api) => (await api.must<any[]>('GET', 'priceLists')).flat(3);
const dailyList = (group: any) => group?.priceLists.find((x: any) => x.unit === 'day' && !['cummulating', 'daytime'].includes(x.graduation));

export async function dailyLine(api: Api, heater: any, price: number, discount = 0) {
  const groupId = groupOf(heater);
  const group = (await priceGroups(api)).find((g: any) => g._id === groupId);
  const pl = dailyList(group);
  if (!pl) throw new Error(`no daily price list for heater group ${groupId}`);
  return {
    typeGroup: 'equipment',
    priceList: pl._id,
    group: group._id,
    class: pl.class,
    unit: 'day',
    qty: 1,
    price,
    days: 30,
    discount,
    pricePerTimes: pl.pricePerTimes,
    description: 'QA daily line',
  };
}

/** Rebuilds the billing template from the proposal and deliveries, then reads equipment billing as of `date` (API only accepts YYYY-MM-DD). */
export async function equipmentBilling(api: Api, project: Project, date = new Date()) {
  await api.must('GET', `billingTemplateGenerate?id=${project._id}`);
  return api.must<any>('GET', `billingEquipment?id=${project._id}&date=${date.toISOString().slice(0, 10)}`);
}

type Cleanup = (label: string, fn: () => Promise<unknown>) => void;

/** Active project (started 12 days ago) with one free heater delivered 10 days ago, billed daily at `price`. */
export async function rentedHeater(api: Api, name: string, cleanup: Cleanup, worker: number, opts: { price?: number; discount?: number } = {}) {
  const daily = new Set((await priceGroups(api)).filter(dailyList).map((g: any) => g._id));
  const [heater] = await freeHeaters(api, worker, 1, (h) => h.heaterGroup?.energySource !== 'electricity' && daily.has(groupOf(h)));
  const line = await dailyLine(api, heater, opts.price ?? 151, opts.discount ?? 0);
  const project = await createProject(api, { subName: name, state: 'active', startOffset: -12, equipments: [line] });
  cleanup('delete project', () => deleteProject(api, project));
  const note = await deliver(api, project, 'heaters', [heater], daysAgo(10));
  return { project, heater, note };
}

/** Project totals as the billing dashboard sees them (per section: total, billed delta). */
export const projectBilling = (api: Api, project: Project) => api.must<any>('GET', `billingByProject?id=${project._id}`);

/** Invoices everything due, with the payload the billing dashboard's Invoice button sends. */
export async function invoiceAll(api: Api, project: Project) {
  await api.must('GET', `billingTemplateGenerate?id=${project._id}`);
  const p = await projectBilling(api, project);
  return api.must<any>('POST', 'billing', {
    project: p,
    priceWork: p.totalWorkDelta,
    priceEnergy: p.totalEnergyDelta,
    priceEquipment: p.totalEquipmentDelta,
    priceAdditionalServices: p.totalAdditionalServicesDelta,
    energy: p.billingTemplate?.energy ?? [],
    equipments: p.billingTemplate?.equipments ?? [],
    additionalServices: p.additionalServices ?? [],
    untilDate: new Date(),
  });
}

/** Additional service dated yesterday; total = price x (1 - discount%) x quantity when billable. */
export const addService = (api: Api, project: Project, s: { price: number; quantity: number; discount?: number; billable?: boolean }) =>
  api.must<any>('POST', 'additionalServices', {
    project: project._id,
    date: daysAgo(1),
    description: 'QA service',
    discount: 0,
    billable: true,
    ...s,
  });
