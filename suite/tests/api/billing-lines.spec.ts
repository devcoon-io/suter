import { test, expect } from '../../src/fixtures';
import { createProject, deleteProject } from '../../src/data/projects';
import { bookableEmployee, createTimeSheet } from '../../src/data/timeSheets';
import { addService, equipmentBilling, invoiceAll, projectBilling, rentedHeater } from '../../src/data/billing';
import { undoDelivery } from '../../src/data/devices';

const tomorrow = () => new Date(Date.now() + 86_400_000).toISOString().slice(0, 10);

// Our projects have no abacusId, so POST billing stays in the DB. Project delete removes time sheets and billings.
test.describe('billing lines', () => {
  test('work is billed only once the time sheet is approved', async ({ tenant, uniq, cleanup }) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('Billing work'), state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));
    const sheet = await createTimeSheet(api, p, (await bookableEmployee(api))._id);

    const work = () => api.must<any>('GET', `billingWork?id=${p._id}&date=${tomorrow()}`);
    expect((await work()).invoicingList.total).toBe(0);
    expect((await projectBilling(api, p)).totalWorkDelta).toBe(0);

    await api.must('PUT', `timeSheetApproval/${sheet._id}`, {});
    const w = await work();
    const lines = w.invoicingList.records.filter((r: any) => r.invoiceType === 1);
    expect(lines.map((r: any) => r.quantity)).toEqual([11]);
    const expected = lines[0].quantity * lines[0].price * (1 - (lines[0].discount ?? 0) / 100);
    expect(expected).toBeGreaterThan(0);
    expect(w.invoicingList.total).toBeCloseTo(expected, 2);
    expect(w.accumulated).toBeCloseTo(expected, 2);

    const b = await projectBilling(api, p);
    expect(b.totalPriceWork).toBeCloseTo(expected, 2);
    expect(b.totalWorkDelta).toBeCloseTo(expected, 2);
    expect(b.totalAll).toBeCloseTo(expected, 2);
  });

  test('additional services: discount applies, non-billable ones are left out', async ({ tenant, uniq, cleanup }) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('Billing services'), state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));
    for (const s of [
      { price: 120, quantity: 2, discount: 10 },
      { price: 50, quantity: 3 },
      { price: 999, quantity: 1, billable: false },
    ]) {
      const created = await addService(api, p, s);
      cleanup('delete service', () => api.must('DELETE', `additionalServices/${created._id}`));
    }

    const b = await projectBilling(api, p);
    expect(b.totalPriceAdditionalServices).toBeCloseTo(216 + 150, 2);
    expect(b.totalAdditionalServicesDelta).toBeCloseTo(366, 2);
    expect(b.totalAll).toBeCloseTo(b.totalPriceWork + b.totalPriceEnergy + b.totalPriceEquipment + 366, 2);
  });

  test('every section adds up to the project total and invoicing clears what is due', async ({ tenant, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const { project: p, note } = await rentedHeater(api, uniq('Billing all'), cleanup, info.parallelIndex);
    cleanup('undo delivery', () => undoDelivery(api, note));
    const svc = await addService(api, p, { price: 100, quantity: 2 });
    cleanup('delete service', () => api.must('DELETE', `additionalServices/${svc._id}`));
    const sheet = await createTimeSheet(api, p, (await bookableEmployee(api))._id);
    await api.must('PUT', `timeSheetApproval/${sheet._id}`, {});

    await api.must('GET', `billingTemplateGenerate?id=${p._id}`);
    const before = await projectBilling(api, p);
    expect(before.totalPriceEquipment).toBe(1661);
    expect(before.totalPriceAdditionalServices).toBe(200);
    expect(before.totalPriceWork).toBeGreaterThan(0);
    const sum = before.totalPriceWork + before.totalPriceEnergy + before.totalPriceEquipment + before.totalPriceAdditionalServices;
    expect(before.totalAll).toBeCloseTo(sum, 2);
    expect(before.totalDelta).toBeCloseTo(sum, 2);

    const billing = await invoiceAll(api, p);
    cleanup('delete invoice', () => api.must('DELETE', `billing/${billing._id}`));
    expect(billing.priceEquipment).toBe(1661);
    expect(billing.priceAdditionalServices).toBe(200);
    expect(billing.priceWork).toBeCloseTo(before.totalPriceWork, 2);

    const after = await projectBilling(api, p);
    expect(after.totalAll).toBeCloseTo(sum, 2);
    expect(after.totalBilled).toBeCloseTo(sum, 2);
    expect([after.totalWorkDelta, after.totalEquipmentDelta, after.totalAdditionalServicesDelta, after.totalDelta]).toEqual([0, 0, 0, 0]);
  });

  test('a second invoice only bills the days since the first', async ({ tenant, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const { project: p, note } = await rentedHeater(api, uniq('Billing again'), cleanup, info.parallelIndex);
    cleanup('undo delivery', () => undoDelivery(api, note));
    const first = await invoiceAll(api, p);
    cleanup('delete invoice', () => api.must('DELETE', `billing/${first._id}`));
    expect(first.priceEquipment).toBe(1661);

    const now = await equipmentBilling(api, p);
    expect([now.total, now.totalBilling, now.accumulated]).toEqual([1661, 1661, 0]);
    // Three more days on site: only those are due.
    const later = await equipmentBilling(api, p, new Date(Date.now() + 3 * 86_400_000));
    expect([later.total, later.totalBilling, later.accumulated]).toEqual([14 * 151, 1661, 3 * 151]);
  });

  test('an invoiced additional service is not billed again, and is due again once the invoice is deleted', async ({ tenant, uniq, cleanup }) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('Billing rebill'), state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));
    const svc = await addService(api, p, { price: 80, quantity: 1 });
    cleanup('delete service', () => api.must('DELETE', `additionalServices/${svc._id}`));

    const billing = await invoiceAll(api, p);
    expect(billing.priceAdditionalServices).toBe(80);
    let b = await projectBilling(api, p);
    expect([b.totalPriceAdditionalServices, b.totalAdditionalServicesDelta, b.totalDelta]).toEqual([80, 0, 0]);

    await api.must('DELETE', `billing/${billing._id}`);
    b = await projectBilling(api, p);
    expect(b.totalAdditionalServicesDelta).toBe(80);
  });
});
