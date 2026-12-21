import { test, expect } from '../../src/fixtures';
import { qaCustomer } from '../../src/data/refs';
import { deleteProject } from '../../src/data/projects';
import { OfferWizard } from '../../src/ui/offer';
import { chf, downloadPdf } from '../../src/ui/pdf';

// The offer PDF is built in the browser (jsPDF) from the saved offer; we only use "Save offer" (download).
// Never clicked: print, ownCloud upload, DocuSign, order confirmation.
test.describe('offer PDF', () => {
  for (const hideRental of [false, true]) {
    test(`PDF shows the offer's lines and totals${hideRental ? ', without the hidden rental subtotal' : ''}`, { annotation: { type: 'description', description: `Signs in as super user on tenant SET and creates a Warm Air offer for a QA test customer with 2 x "Mobile Warmluft-Heizung S 50" (2'460.00)${hideRental ? ', with the Rental equipment subtotal unticked' : ''}, then downloads the offer PDF from the project. Passes when the file is named SET_OF_...pdf and shows the offer number, the project name, every rental line with its days, daily price and amount, ${hideRental ? 'no rental equipment subtotal' : 'the rental equipment subtotal'}, and the same net and gross totals as the offer form.` } }, async ({ tenant, openAs, uniq, cleanup }) => {
      const api = await tenant('SET');
      const customer = await qaCustomer(api);
      const page = await openAs('super_user', '/projects/offerRequest', { tenant: 'SET' });
      const wizard = new OfferWizard(page);
      await wizard.application({ application: 'Warm Air', subName: uniq('Offer PDF'), customer: customer.name });
      const heater = page.getByRole('row').filter({ hasText: 'Mobile Warmluft-Heizung S 50' }).first();
      await heater.getByRole('textbox').first().fill('2');
      await heater.getByRole('textbox').first().press('Tab');
      await expect(heater).toContainText("2'460.00");
      await expect.poll(() => wizard.total('Total net (without VAT)')).toBeGreaterThan(0);
      const net = await wizard.total('Total net (without VAT)');
      const gross = await wizard.total('Total incl. VAT');
      if (hideRental) {
        const box = page.getByRole('row', { name: /^Subtotal Rental Equipment/ }).locator('mat-checkbox');
        await box.click();
        await expect(box.locator('input')).not.toBeChecked();
      }

      await wizard.toShipping(customer.name);
      const created = page.waitForResponse((r) => r.request().method() === 'POST' && /\/api\/project$/.test(r.url()));
      await page.getByRole('button', { name: 'create' }).click();
      const project = await (await created).json();
      cleanup('delete project', () => deleteProject(api, project));
      await expect(page).toHaveURL(new RegExp(`/projects/kanbanBoard/${project._id}`));
      const [offer] = await api.must<any[]>('GET', `proposalsByProject?id=${project._id}`);
      expect(offer.objects[0].showSubtotalnetequipment).toBe(!hideRental);

      await page.goto(`/projects/kanbanBoard/${project._id}?navItem=proposal`);
      const save = page.locator('mat-expansion-panel-header mat-icon', { hasText: /^\s*save_as\s*$/ }).last();
      const pdf = await downloadPdf(page, () => save.click());
      const text = pdf.text;

      expect(pdf.name).toMatch(/^SET_OF_.*\.pdf$/);
      expect(text).toContain(`${offer.number}-${offer.version}`);
      expect(text.join(' ')).toContain(project.subName ?? project.name.split(', ')[1]);

      // Every rental line: description, days, daily price and qty x days x price.
      const rental = offer.objects[0].equipments.filter((e: any) => e.days && e.price);
      expect(rental.length).toBeGreaterThan(0);
      let rentalSum = 0;
      for (const e of rental) {
        const amount = (e.qty || 1) * e.days * e.price;
        rentalSum += amount;
        const title = e.description.replace(/<[^>]+>/g, '\n').split('\n').map((s: string) => s.trim()).find(Boolean);
        const at = text.indexOf(title);
        expect(at, `line "${title}" in the PDF`).toBeGreaterThan(-1);
        expect(text.slice(at, at + 20)).toEqual(expect.arrayContaining([String(e.days), chf(e.price), chf(amount)]));
      }

      // Later pages hold sample objects ("Halle Eins"...) with their own subtotals; check only our object.
      const ours = text.slice(0, text.indexOf('Subtotal Energie'));
      const subtotal = ours.indexOf('Subtotal Mietequipment');
      if (hideRental) expect(subtotal).toBe(-1);
      else expect(ours.slice(subtotal, subtotal + 3)).toContain(chf(rentalSum));
      // Totals rows of our offer, printed like every other amount (two decimals).
      const amountAfter = (label: string) => {
        const at = text.indexOf(label, ours.length);
        return text.slice(at + 1, at + 5).find((t: string) => /\d/.test(t));
      };
      // Totals print with 3 decimals since 15 Dec (qa-2498 fixes).
      expect(amountAfter('Nettosumme ohne MWST')).toBe(chf(net, 3));
      expect(amountAfter('Gesamtsumme inkl. MWST')).toBe(chf(gross, 3));
    });
  }
});
