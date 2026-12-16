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
export async function dailyLine(api: Api, heater: any, price: number, discount = 0) {
  const groupId = heater.heaterGroup?._id ?? heater.heaterGroup;
  const groups = (await api.must<any[]>('GET', 'priceLists')).flat(3);
  const group = groups.find((g: any) => g._id === groupId);
  const pl = group?.priceLists.find((x: any) => x.unit === 'day' && !['cummulating', 'daytime'].includes(x.graduation));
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
  const [heater] = await freeHeaters(api, worker, 1);
  const line = await dailyLine(api, heater, opts.price ?? 151, opts.discount ?? 0);
  const project = await createProject(api, { subName: name, state: 'active', startOffset: -12, equipments: [line] });
  cleanup('delete project', () => deleteProject(api, project));
  const note = await deliver(api, project, 'heaters', [heater], daysAgo(10));
  return { project, heater, note };
}
