import { test, expect } from '../../src/fixtures';

const DAY = 24 * 3600 * 1000;
const isoDay = (ms: number) => new Date(ms).toISOString().slice(0, 10);

test.describe('billing dashboard', () => {
  test('final-invoice phase lists only projects in post-processing @smoke', { annotation: { type: 'description', description: 'Opens the billing dashboard in SET with the final-invoice phase selected, using existing staging data. Every project listed must be in post-processing, the count must match the list, and it must contain exactly the post-processing projects from the unfiltered dashboard.' } }, async ({ tenant }) => {
    const api = await tenant('SET');
    const all = await api.must<any>('GET', 'billingDashboardByQuery');
    const closing = await api.must<any>('GET', 'billingDashboardByQuery?phase=closing');

    expect(closing.count).toBe(closing.projects.length);
    for (const p of closing.projects) expect(p.state, p.name).toBe('postProcessing');
    const expected = all.projects.filter((p: any) => p.state === 'postProcessing').map((p: any) => p._id);
    expect(closing.projects.map((p: any) => p._id).sort()).toEqual(expected.sort());
  });

  test('initial and recurring phases split active projects by whether they were billed', { annotation: { type: 'description', description: 'Opens the billing dashboard in SET with the initial and then the recurring phase, using existing staging data. Initial must list only active projects that were never invoiced, and recurring only active projects that already have at least one invoice.' } }, async ({ tenant }) => {
    const api = await tenant('SET');
    const initial = await api.must<any>('GET', 'billingDashboardByQuery?phase=initial');
    const recurring = await api.must<any>('GET', 'billingDashboardByQuery?phase=recurring');

    for (const p of initial.projects) {
      expect(p.state, p.name).toBe('active');
      expect(p.billings?.length ?? 0, p.name).toBe(0);
    }
    for (const p of recurring.projects) {
      expect(p.state, p.name).toBe('active');
      expect(p.billings.length, p.name).toBeGreaterThan(0);
    }
  });

  test('totals count every listed project', { annotation: { type: 'description', description: 'Opens the billing dashboard in SET limited to 5 projects per page, using existing staging data. At most 5 projects must be shown, and the project count in the totals must equal the overall number of matching projects.' } }, async ({ tenant }) => {
    const api = await tenant('SET');
    const r = await api.must<any>('GET', 'billingDashboardByQuery?limit=5');
    expect(r.projects.length).toBeLessThanOrEqual(5);
    expect(r.totals.projectCount).toBe(r.count);
  });
});

test.describe('statistics', () => {
  test('deleted opportunities report returns only reason and date, within the chosen range', { annotation: { type: 'description', description: 'Runs the deleted opportunities statistics report in SET for the last 12 months, using existing staging data. Each row must contain only the deletion reason and deletion date (no other opportunity details), and no deletion date may lie before the chosen start date.' } }, async ({ tenant }) => {
    const api = await tenant('SET');
    const from = Date.now() - 365 * DAY;
    const rows = await api.must<any[]>('GET', `opportunitiesDeletedByDate?dateFrom=${isoDay(from)}&dateTo=${isoDay(Date.now())}`);

    expect(Array.isArray(rows)).toBe(true);
    for (const r of rows) {
      expect(Object.keys(r).every((k) => ['_id', 'deletedReason', 'dateOfDeletion'].includes(k))).toBe(true);
      if (r.dateOfDeletion) expect(new Date(r.dateOfDeletion).getTime()).toBeGreaterThanOrEqual(from - DAY);
    }
  });
});

test.describe('equipment groups', () => {
  test('own-tenant filter returns only that tenant’s groups', { annotation: { type: 'description', description: 'Loads the equipment groups in SET, once for all tenants and once for the own tenant only. The own list must not be empty, must belong to a single company, must be part of the full list, and must contain only groups that count for utilization and are not archived.' } }, async ({ tenant }) => {
    const api = await tenant('SET');
    const all = await api.must<any[]>('GET', 'equipmentGroups');
    const own = await api.must<any[]>('GET', 'equipmentGroups?own=true');

    expect(own.length).toBeGreaterThan(0);
    expect(new Set(own.map((g) => String(g.companyId))).size).toBe(1);
    const allIds = new Set(all.map((g) => g._id));
    for (const g of own) {
      expect(allIds.has(g._id), g.name).toBe(true);
      expect(g.utilization, g.name).toBe(true);
      expect(g.archived ?? false, g.name).toBe(false);
    }
  });
});
