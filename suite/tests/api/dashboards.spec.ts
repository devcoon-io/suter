import { test, expect } from '../../src/fixtures';

const DAY = 24 * 3600 * 1000;
const isoDay = (ms: number) => new Date(ms).toISOString().slice(0, 10);

test.describe('billing dashboard', () => {
  test('final-invoice phase lists only projects in post-processing @smoke', async ({ tenant }) => {
    const api = await tenant('SET');
    const all = await api.must<any>('GET', 'billingDashboardByQuery');
    const closing = await api.must<any>('GET', 'billingDashboardByQuery?phase=closing');

    expect(closing.count).toBe(closing.projects.length);
    for (const p of closing.projects) expect(p.state, p.name).toBe('postProcessing');
    const expected = all.projects.filter((p: any) => p.state === 'postProcessing').map((p: any) => p._id);
    expect(closing.projects.map((p: any) => p._id).sort()).toEqual(expected.sort());
  });

  test('initial and recurring phases split active projects by whether they were billed', async ({ tenant }) => {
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

  test('totals count every listed project', async ({ tenant }) => {
    const api = await tenant('SET');
    const r = await api.must<any>('GET', 'billingDashboardByQuery?limit=5');
    expect(r.projects.length).toBeLessThanOrEqual(5);
    expect(r.totals.projectCount).toBe(r.count);
  });
});

test.describe('statistics', () => {
  test('deleted opportunities report returns only reason and date, within the chosen range', async ({ tenant }) => {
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
  test('own-tenant filter returns only that tenant’s groups', async ({ tenant }) => {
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
