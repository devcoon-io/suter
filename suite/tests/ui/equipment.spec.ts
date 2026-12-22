import { test, expect } from '../../src/fixtures';
import { createProject, deleteProject } from '../../src/data/projects';
import { freeHeaters, planHeater, unplan } from '../../src/data/devices';

const idOf = (s: any) => String(s?._id ?? s);

test.describe('equipment pages (UI)', () => {
  test('silo detail shows the filling level in percent and amount', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET. Sets the test silo "QA2356 OIL-SYSTEM-003 Internal tank" to a 40 % filling level and opens its detail page. Passes when it shows 40% with an orange meter, the matching amount (40 % of the silo\'s capacity, in litres or tons) and today\'s date as time of last measurement. The old level is restored afterwards; skipped if the test silo is missing.' } }, async ({ tenant, openAs, cleanup }) => {
    const api = await tenant('SET');
    // No supplier, so no reminder mail. Not the tank silos.spec.ts uses.
    const silo = (await api.must<any[]>('GET', 'silos')).find((s) => s.serial === 'QA2356 OIL-SYSTEM-003 Internal tank');
    test.skip(!silo, 'QA silo not in SET');
    expect(silo.supplier ?? null).toBeNull();
    cleanup('restore level', () => api.must('POST', 'siloFillingLevel', { id: silo._id, fillingLevel: silo.fillingLevel ?? 0 }));
    await api.must('POST', 'siloFillingLevel', { id: silo._id, fillingLevel: 40 });

    const page = await openAs('super_user', `/devices/silos/silo/${silo._id}`, { tenant: 'SET' });
    const row = (label: string | RegExp) => page.getByRole('row').filter({ hasText: label });
    await expect(row('Filling Level (%)')).toContainText('40%');
    const amount = (40 * silo.maxLoad) / 100;
    await expect(row(/Filling Level \((l|t)\)/)).toContainText(`${amount.toFixed(1)}`);
    await expect(row('Filling Level (%)').locator('.meter-percent').first()).toHaveClass(/\borange\b/);
    const d = new Date();
    const stamp = `${String(d.getDate()).padStart(2, '0')}.${String(d.getMonth() + 1).padStart(2, '0')}.${d.getFullYear()}`;
    await expect(row('Time stamp of last measurement')).toContainText(stamp);
  });

  test('peripheral inventory marks stock faulty and writes the inventory log', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET, opens Equipment > Peripherals and opens the inventory dialog of the test peripheral "QA-PERI-3". Moves 1 item in one storage from Available to Faulty and clicks Update. Passes when that storage has one more faulty item with the same total quantity and the inventory log has an entry Available to Faulty, quantity 1. Stock and log are restored afterwards; skipped if the peripheral is missing.' } }, async ({ tenant, openAs, cleanup }) => {
    const api = await tenant('SET');
    const NAME = 'QA-PERI-3';
    const peri = (await api.must<any[]>('GET', 'peripherals')).find((x) => x.description === NAME);
    test.skip(!peri, `${NAME} not in SET`);
    const slot = peri.storages.find((s: any) => s.quantity - (s.quantityFaulty ?? 0) >= 1);
    expect(slot, `${NAME} needs an available item`).toBeTruthy();
    const storageName = (await api.must<any[]>('GET', 'storages')).find((s) => s._id === idOf(slot.storage))?.name;
    const original = await api.must<any>('GET', `peripheral?id=${peri._id}`);
    const since = new Date(Date.now() - 60_000);
    cleanup('restore stock and log', async () => {
      await api.must('PUT', 'peripheral', { _id: original._id, quantity: original.quantity, quantityFaulty: original.quantityFaulty, storages: original.storages.map((s: any) => ({ ...s, storage: idOf(s.storage) })) });
      const until = new Date(Date.now() + 60_000);
      const logs = await api.must<any[]>('GET', `inventoryLog?startDate=${since.toISOString()}&endDate=${until.toISOString()}`);
      for (const l of logs.filter((l) => idOf(l.peripheral) === peri._id && idOf(l.employee) === api.claims._id)) await api.delete(`inventoryLog/${l._id}`);
    });

    const page = await openAs('super_user', '/devices/peripherals', { tenant: 'SET' });
    await page.locator('app-search-field input').fill(NAME);
    const item = page.getByRole('row').filter({ hasText: NAME }).first();
    await item.locator('mat-icon[data-mat-icon-name="icon-clipboard-check"]').click();
    const dlg = page.getByRole('dialog').filter({ hasText: `${NAME} Inventory` });
    await expect(dlg).toBeVisible();

    const pick = async (field: RegExp, option: string | RegExp) => {
      await dlg.getByRole('combobox', { name: field }).click();
      await page.getByRole('option', { name: option }).first().click();
    };
    await pick(/^Storage/, storageName);
    await pick(/^From Status/, 'Available');
    await dlg.getByRole('textbox', { name: /^Quantity/ }).fill('1');
    await pick(/^To Status/, 'Faulty');
    const put = page.waitForResponse((r) => r.request().method() === 'PUT' && /\/api\/peripheral\b/.test(r.url()));
    const log = page.waitForResponse((r) => r.request().method() === 'POST' && /\/api\/inventoryLog$/.test(r.url()));
    await dlg.getByRole('button', { name: 'update', exact: true }).click();
    expect((await put).status()).toBe(200);
    expect((await log).status()).toBe(200);

    const after = await api.must<any>('GET', `peripheral?id=${peri._id}`);
    const s = after.storages.find((x: any) => idOf(x.storage) === idOf(slot.storage));
    expect(s.quantityFaulty).toBe((slot.quantityFaulty ?? 0) + 1);
    expect(s.quantity).toBe(slot.quantity);
    const until = new Date(Date.now() + 60_000);
    const logs = await api.must<any[]>('GET', `inventoryLog?startDate=${since.toISOString()}&endDate=${until.toISOString()}`);
    expect(logs.filter((l) => idOf(l.peripheral) === peri._id)).toEqual(
      expect.arrayContaining([expect.objectContaining({ prevState: 'available', nextState: 'faulty', quantity: 1 })])
    );
  });

  test('utilization lists a planned heater under Active for its project', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET with a new active project that has one free warm-air heater planned on it. Opens Equipment > Utilization for warm air over the project\'s dates, then expands the heater\'s group and its Active row. Passes when the new project is listed there.' } }, async ({ tenant, companies, openAs, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const company = companies.find((c) => c.alias.toUpperCase() === 'SET')!._id;
    const groups = (await api.must<any>('GET', `utilizationEquipmentsGroup?companies=${company}&category=air`)).air ?? [];
    const groupOf = (h: any) => groups.find((g: any) => String(g._id) === idOf(h.heaterGroup));
    const [heater] = await freeHeaters(api, info.parallelIndex, 1, (h) => !!groupOf(h));
    expect(heater, 'a free warm-air heater in a utilization group').toBeTruthy();
    const sub = uniq('Util UI');
    const p = await createProject(api, { subName: sub, state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));
    const obj = await planHeater(api, p, heater);
    cleanup('unplan', () => unplan(api, p));
    const group = groupOf(heater);
    const groupName = group.name?.en ?? group.name;

    const day = (d: string) => d.slice(0, 10);
    const page = await openAs('super_user', `/devices/utilization?category=air&tenants=${company}&startDate=${day(obj.startDate)}&endDate=${day(obj.endDate)}&hideZero=true`, { tenant: 'SET' });
    const rows = page.locator('.names .name-row');
    await rows.filter({ hasText: groupName }).first().click();
    await rows.filter({ hasText: /^\s*\S*\s*Active\s*$/ }).first().click();
    await expect(page.locator('.names a.name', { hasText: sub })).toBeVisible();
  });
});
