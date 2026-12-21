import { test, expect } from '../../src/fixtures';
import { createProject, deleteProject, getProject } from '../../src/data/projects';
import { approve, createNote, deliver, returnDevices, undoDelivery } from '../../src/data/devices';

// Shared QA stock in SET. Stock moves on approval are not awaited by the API, so reads poll.
const ITEMS = [
  { field: 'tools', list: 'equipmentTools?state=all', name: 'QA-TOOL-1', get: (id: string) => `equipmentTool?_id=${id}` },
  { field: 'spareParts', list: 'spareParts', name: 'QA-SP-1', get: (id: string) => `sparePart?id=${id}` },
] as const;

const idOf = (s: any) => String(s?._id ?? s);

for (const item of ITEMS) {
  test.describe(`${item.field} stock`, () => {
    test.describe.configure({ mode: 'serial' });

    test(`delivering and returning ${item.name} moves its storage stock`, async ({ tenant, uniq, cleanup }) => {
      const api = await tenant('SET');
      const thing = (await api.must<any[]>('GET', item.list)).find((x) => x.description === item.name);
      test.skip(!thing, `${item.name} not in SET`);
      const slot = thing.storages.reduce((a: any, b: any) => (b.quantity > a.quantity ? b : a));
      const storage = idOf(slot.storage);
      expect(slot.quantity, `${item.name} needs stock`).toBeGreaterThanOrEqual(3);
      const stock = async () => {
        const x = await api.must<any>('GET', item.get(thing._id));
        return x.storages.find((s: any) => idOf(s.storage) === storage)?.quantity;
      };
      const before = await stock();
      const line = { _id: thing._id, storage, qty: 2 };

      const p = await createProject(api, { subName: uniq('Stock'), state: 'active' });
      cleanup('delete project', () => deleteProject(api, p));
      const out = await deliver(api, p, item.field, [line]);
      let returned = false;
      cleanup('undo delivery', () => (returned ? Promise.resolve() : undoDelivery(api, out)));

      await expect.poll(stock, { message: 'stock after delivery' }).toBe(before - 2);
      const onSite = (await getProject(api, p._id)).materialList?.[item.field] ?? [];
      expect(onSite.reduce((n: number, l: any) => n + l.quantity, 0)).toBe(2);
      if (item.field === 'tools') {
        expect((await api.must<any>('GET', item.get(thing._id))).state).toBe('inUse');
        const from = new Date(Date.now() - 86_400_000).toISOString();
        const to = new Date(Date.now() + 86_400_000).toISOString();
        const history = await api.must<any[]>('GET', `materialList/toolHistory?id=${thing._id}&startDate=${from}&endDate=${to}`);
        expect(history.map((h) => h.project?._id)).toContain(p._id);
      }

      const tooMany = await createNote(api, p, 'returns', item.field, [{ ...line, qty: 3 }]);
      expect(tooMany.status).toBe(409);
      expect(tooMany.json.code).toBe('RETURN_EXCEEDS_ON_SITE');

      await returnDevices(api, p, item.field, [line]);
      returned = true;
      await expect.poll(stock, { message: 'stock after return' }).toBe(before);
      expect((await getProject(api, p._id)).materialList?.[item.field] ?? []).toHaveLength(0);
      if (item.field === 'tools') await expect.poll(async () => (await api.must<any>('GET', item.get(thing._id))).state).toBe('active');
    });
  });
}

test('a spare part delivery beyond stock never takes stock below zero', async ({ tenant, uniq, cleanup }) => {
  const api = await tenant('SET');
  const part = (await api.must<any[]>('GET', 'spareParts')).find((x) => x.description === 'QA-SP-2');
  test.skip(!part, 'QA-SP-2 not in SET');
  const slot = part.storages.reduce((a: any, b: any) => (b.quantity > a.quantity ? b : a));
  const storage = idOf(slot.storage);
  const p = await createProject(api, { subName: uniq('Stock'), state: 'active' });
  cleanup('delete project', () => deleteProject(api, p));

  const c = await createNote(api, p, 'deliveries', 'spareParts', [{ _id: part._id, storage, qty: slot.quantity + 5 }]);
  // Not undoDelivery: undo adds the quantity back even though approval never took it.
  if (c.note) cleanup('remove note', () => api.must('DELETE', `materialList/${c.note!._id}`));
  const a = c.note ? await approve(api, c.note) : null;
  const after = (await api.must<any>('GET', `sparePart?id=${part._id}`)).storages.find((s: any) => idOf(s.storage) === storage).quantity;
  expect(after, 'stock never goes negative').toBeGreaterThanOrEqual(0);
  if (c.status < 400 && a?.ok)
    test.info().annotations.push({
      type: 'known gap',
      description: `delivery of ${slot.quantity + 5} with ${slot.quantity} in stock was approved; stock stayed ${after} and the project shows the parts on site`,
    });
});
