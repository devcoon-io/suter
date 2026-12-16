import { test, expect } from '../../src/fixtures';
import { returnDevices } from '../../src/data/devices';
import { daysAgo, equipmentBilling, rentedHeater } from '../../src/data/billing';

// Equipment rental: qty x days x daily price, the delivery day counts as a full day.
test.describe('equipment billing', () => {
  test('heater on site for 11 days bills 11 x daily price @smoke', async ({ tenant, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const { project: p, note } = await rentedHeater(api, uniq('Billing'), cleanup, info.parallelIndex);
    cleanup('undo delivery', () => api.delete(`materialList/${note._id}/log`));

    const b = await equipmentBilling(api, p);
    expect(b.invoicingList.map((x: any) => [x.qty, x.days])).toEqual([[1, 11]]);
    expect(b.billingTemplate.equipments.map((x: any) => [x.days, x.total])).toEqual([[11, 1661]]);
    expect(b.total).toBe(1661);
    expect(b.totalBilling).toBe(0);
    expect(b.accumulated).toBe(b.total - b.totalBilling);
  });

  test('billing stops on the return date and counts up to a past date', async ({ tenant, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const { project: p, heater, note } = await rentedHeater(api, uniq('Billing'), cleanup, info.parallelIndex);
    let returned = false;
    cleanup('undo delivery', () => (returned ? Promise.resolve() : api.delete(`materialList/${note._id}/log`)));
    await returnDevices(api, p, 'heaters', [heater], daysAgo(4));
    returned = true;

    expect((await equipmentBilling(api, p)).total).toBe(7 * 151);
    expect((await equipmentBilling(api, p, daysAgo(6))).total).toBe(5 * 151);
  });

  test('line discount comes off the rental', async ({ tenant, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const { project: p, note } = await rentedHeater(api, uniq('Billing'), cleanup, info.parallelIndex, { discount: 10 });
    cleanup('undo delivery', () => api.delete(`materialList/${note._id}/log`));

    expect((await equipmentBilling(api, p)).total).toBeCloseTo(1661 * 0.9, 2);
  });
});
