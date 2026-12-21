import { test, expect } from '../../src/fixtures';
import { returnDevices } from '../../src/data/devices';
import { daysAgo, equipmentBilling, rentedHeater } from '../../src/data/billing';

// Equipment rental: qty x days x daily price, the delivery day counts as a full day.
test.describe('equipment billing', () => {
  test('heater on site for 11 days bills 11 x daily price @smoke', { annotation: { type: 'description', description: 'A heater is delivered to a new test project in SET 10 days ago, at a daily price of 151 CHF (the delivery day counts as a full day). The equipment billing must show 1 heater x 11 days and a total of 1661 CHF (11 x 151 CHF), with nothing billed yet and the full 1661 CHF due.' } }, async ({ tenant, uniq, cleanup }, info) => {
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

  test('billing stops on the return date and counts up to a past date', { annotation: { type: 'description', description: 'A heater is delivered to a new test project in SET 10 days ago at 151 CHF a day and returned 4 days ago. The rental total must be 1057 CHF (7 days x 151 CHF, delivery and return day both counted), and looking back to 6 days ago it must be 755 CHF (5 days x 151 CHF).' } }, async ({ tenant, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const { project: p, heater, note } = await rentedHeater(api, uniq('Billing'), cleanup, info.parallelIndex);
    let returned = false;
    cleanup('undo delivery', () => (returned ? Promise.resolve() : api.delete(`materialList/${note._id}/log`)));
    await returnDevices(api, p, 'heaters', [heater], daysAgo(4));
    returned = true;

    expect((await equipmentBilling(api, p)).total).toBe(7 * 151);
    expect((await equipmentBilling(api, p, daysAgo(6))).total).toBe(5 * 151);
  });

  test('line discount comes off the rental', { annotation: { type: 'description', description: 'A heater is delivered to a new test project in SET 10 days ago at 151 CHF a day, with a 10% discount on the offer line. The rental total must be 1494.90 CHF (11 days x 151 CHF minus 10%).' } }, async ({ tenant, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const { project: p, note } = await rentedHeater(api, uniq('Billing'), cleanup, info.parallelIndex, { discount: 10 });
    cleanup('undo delivery', () => api.delete(`materialList/${note._id}/log`));

    expect((await equipmentBilling(api, p)).total).toBeCloseTo(1661 * 0.9, 2);
  });
});
