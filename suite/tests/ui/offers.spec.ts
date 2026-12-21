import { test, expect } from '../../src/fixtures';
import { qaCustomer } from '../../src/data/refs';
import { deleteProject, getProject } from '../../src/data/projects';
import { OfferWizard, money } from '../../src/ui/offer';

const round = (n: number) => Math.round(n * 100) / 100;

// One line edited per application; minBefore waits for the template lines to load.
const edits: Record<string, { row: string; qty: number; amount: string; minBefore: number }> = {
  'Warm Air': { row: 'Mobile Warmluft-Heizung S 50', qty: 2, amount: "2'460.00", minBefore: 1 }, // 30 days at 41.00
  Dehumidification: { row: 'Montage / Demontage', qty: 2, amount: '220.00', minBefore: 0 }, // 110.00 an hour, template starts at 0
};

// Saving runs POST /project (also makes an ownCloud folder) and POST /proposalPostByProject.
// Discounts stay under 30 %, above that the server mails the high-discount list.
test.describe('offers (UI)', () => {
  for (const application of ['Warm Air', 'Hot Water', 'Dehumidification', 'Sales']) {
    test(`new ${application} offer is priced and saved as an offered project @smoke`, { annotation: { type: 'description', description: `Signs in as super user on tenant SET and fills the new offer form for ${application} with a QA test customer.${edits[application] ? ` Changes the quantity of "${edits[application].row}" to ${edits[application].qty}: the line must show ${edits[application].amount} and the net total must change by the same difference.` : ''} Passes when the net total is above 0, VAT and the total incl. VAT add up, and Create saves the project as Offered with an offer number and nothing else.` } }, async ({ tenant, openAs, uniq, cleanup }) => {
      const api = await tenant('SET');
      const customer = await qaCustomer(api);
      const subName = uniq(`Offer ${application}`);
      const page = await openAs('super_user', '/projects/offerRequest', { tenant: 'SET' });
      const writes: string[] = [];
      page.on('request', (r) => { if (r.method() !== 'GET' && r.url().includes('/api/')) writes.push(`${r.method()} ${new URL(r.url()).pathname}`); });
      const wizard = new OfferWizard(page);
      await wizard.application({ application, subName, customer: customer.name });

      const edit = edits[application];
      if (edit) {
        const line = page.getByRole('row').filter({ hasText: edit.row }).first();
        await expect(line).toBeVisible();
        await expect.poll(() => wizard.total('Total net (without VAT)')).toBeGreaterThanOrEqual(edit.minBefore);
        const before = await wizard.total('Total net (without VAT)');
        const lineBefore = money(await line.getByRole('cell').nth(-2).innerText());
        await line.getByRole('textbox').first().fill(String(edit.qty));
        await line.getByRole('textbox').first().press('Tab');
        await expect(line).toContainText(edit.amount);
        await expect.poll(() => wizard.total('Total net (without VAT)')).toBe(round(before - lineBefore + money(edit.amount)));
      }
      await expect.poll(() => wizard.total('Total net (without VAT)'), { message: 'default template has priced lines' }).toBeGreaterThan(0);
      const net = await wizard.total('Total net (without VAT)');
      const vat = await wizard.vat();
      expect(vat.amount).toBeCloseTo(net * (vat.rate / 100), 2);
      expect(await wizard.total('Total incl. VAT')).toBeCloseTo(round(net + vat.amount), 2);

      await wizard.toShipping(customer.name);
      const created = page.waitForResponse((r) => r.request().method() === 'POST' && /\/api\/project$/.test(r.url()));
      const proposal = page.waitForResponse((r) => r.request().method() === 'POST' && r.url().includes('/api/proposalPostByProject'));
      await page.getByRole('button', { name: 'create' }).click();
      const project = await (await created).json();
      cleanup('delete project', () => deleteProject(api, project));
      expect((await proposal).status()).toBeLessThan(400);

      await expect(page).toHaveURL(new RegExp(`/projects/kanbanBoard/${project._id}`));
      await expect(page.getByText(subName).first()).toBeVisible();
      const saved = await getProject(api, project._id);
      expect(saved.state).toBe('offered');
      expect(saved.name).toContain(subName);
      const [p0] = await api.must<any[]>('GET', `proposalsByProject?id=${project._id}`);
      expect(p0.number, 'offer number').toBeTruthy();
      expect(writes).toEqual(['POST /api/project', 'POST /api/proposalPostByProject']);
    });
  }

  // SET has no default lines for Cooling, so the offer starts empty.
  test('the offer address gets a Google route with distance and driving time', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET, opens the new offer form, picks Warm Air and enters the test address QA Teststrasse 1, 5242 Lupfig. Passes when the distance (km) and driving time fields fill in from the Google route within 20 seconds; it fails if the "Google route unsuccessful" warning appears.' } }, async ({ openAs }) => {
    const page = await openAs('super_user', '/projects/offerRequest', { tenant: 'SET' });
    await page.getByRole('combobox', { name: 'Application' }).click();
    await page.getByRole('option', { name: 'Warm Air', exact: true }).click();
    await page.getByRole('textbox', { name: 'Postcode' }).fill('5242');
    await page.getByRole('textbox', { name: 'City' }).fill('Lupfig');
    await page.getByRole('textbox', { name: 'Street' }).fill('QA Teststrasse');
    await page.getByRole('textbox', { name: 'Nr.' }).fill('1');
    await page.keyboard.press('Tab');
    const warning = page.locator('.toast').filter({ hasText: 'Google route unsuccessful' });
    // Distance and driving time are disabled inputs filled from the route.
    const route = async () =>
      (await warning.count()) ? 'Google route unsuccessful' : (await page.locator('input[disabled]').evaluateAll((els) => els.map((e) => (e as HTMLInputElement).value))).filter(Boolean).join(' | ');
    await expect.poll(route, { timeout: 20_000 }).toMatch(/km.*\|.*(min|hour)/);
  });

  test('an offer without equipment cannot be created', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET and fills the new offer form for Cooling, which has no default lines, so the net total is 0. Passes when Create shows the message that the offer does not contain any equipment and nothing is saved.' } }, async ({ tenant, openAs, uniq }) => {
    const api = await tenant('SET');
    const customer = await qaCustomer(api);
    const page = await openAs('super_user', '/projects/offerRequest', { tenant: 'SET' });
    const writes: string[] = [];
    page.on('request', (r) => { if (r.method() !== 'GET' && r.url().includes('/api/')) writes.push(`${r.method()} ${new URL(r.url()).pathname}`); });
    const wizard = new OfferWizard(page);
    await wizard.application({ application: 'Cooling', subName: uniq('Offer Empty'), customer: customer.name });
    expect(await wizard.total('Total net (without VAT)')).toBe(0);
    await wizard.toShipping(customer.name);
    await page.getByRole('button', { name: 'create', exact: true }).click();
    await expect(page.getByText(/doesn.t contain any equipment/)).toBeVisible();
    expect(writes).toEqual([]);
  });

  test('an unticked object is left out of the totals and stays unticked after saving', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET and fills a Warm Air offer with two objects, A and B. Unticking object B halves the net total, object A cannot be unticked, and VAT and the total incl. VAT still add up. Passes when the saved offer has object A shown and object B hidden.' } }, async ({ tenant, openAs, uniq, cleanup }) => {
    const api = await tenant('SET');
    const customer = await qaCustomer(api);
    const page = await openAs('super_user', '/projects/offerRequest', { tenant: 'SET' });
    const wizard = new OfferWizard(page);
    await wizard.application({ application: 'Warm Air', subName: uniq('Offer Objects'), customer: customer.name, objects: 2 });
    await expect(page.getByRole('row', { name: /^Subtotal Object B/ })).toBeVisible();
    await expect.poll(() => wizard.total('Total net (without VAT)')).toBeGreaterThan(0);
    const both = await wizard.total('Total net (without VAT)');

    const tick = (name: string) => page.locator(`xpath=//h6[normalize-space()="${name}"]/preceding-sibling::mat-checkbox`);
    await tick('B').click();
    await expect.poll(() => wizard.total('Total net (without VAT)')).toBeCloseTo(both / 2, 1);
    await expect(tick('A').getByRole('checkbox')).toBeDisabled();
    const net = await wizard.total('Total net (without VAT)');
    const vat = await wizard.vat();
    expect(await wizard.total('Total incl. VAT')).toBeCloseTo(round(net + vat.amount), 2);

    await wizard.toShipping(customer.name);
    const created = page.waitForResponse((r) => r.request().method() === 'POST' && /\/api\/project$/.test(r.url()));
    await page.getByRole('button', { name: 'create' }).click();
    const project = await (await created).json();
    cleanup('delete project', () => deleteProject(api, project));
    await expect(page).toHaveURL(new RegExp(`/projects/kanbanBoard/${project._id}`));
    const [saved] = await api.must<any[]>('GET', `proposalsByProject?id=${project._id}`);
    expect(saved.objects.map((o: any) => !!o.hidden)).toEqual([false, true]);
  });

  test('an unticked equipment subtotal is saved as hidden while the totals stay the same', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET and fills a Warm Air offer, then unticks the Rental equipment subtotal: the net total must stay the same. Passes when the saved offer has the rental equipment subtotal hidden and the work subtotal still shown.' } }, async ({ tenant, openAs, uniq, cleanup }) => {
    const api = await tenant('SET');
    const customer = await qaCustomer(api);
    const page = await openAs('super_user', '/projects/offerRequest', { tenant: 'SET' });
    const wizard = new OfferWizard(page);
    await wizard.application({ application: 'Warm Air', subName: uniq('Offer Subtotal'), customer: customer.name });
    await expect.poll(() => wizard.total('Total net (without VAT)')).toBeGreaterThan(0);
    const net = await wizard.total('Total net (without VAT)');

    const row = page.getByRole('row', { name: /^Subtotal Rental Equipment/ });
    const box = row.getByRole('checkbox');
    await expect(box).toBeChecked();
    await row.locator('mat-checkbox').click();
    await expect(box).not.toBeChecked();
    expect(await wizard.total('Total net (without VAT)')).toBe(net);

    await wizard.toShipping(customer.name);
    const created = page.waitForResponse((r) => r.request().method() === 'POST' && /\/api\/project$/.test(r.url()));
    await page.getByRole('button', { name: 'create' }).click();
    const project = await (await created).json();
    cleanup('delete project', () => deleteProject(api, project));
    await expect(page).toHaveURL(new RegExp(`/projects/kanbanBoard/${project._id}`));
    const [saved] = await api.must<any[]>('GET', `proposalsByProject?id=${project._id}`);
    expect(saved.objects[0].showSubtotalnetequipment).toBe(false);
    expect(saved.objects[0].showSubtotalnetwork).not.toBe(false);
  });
});
