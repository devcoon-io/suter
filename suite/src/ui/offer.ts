import { Page, expect } from '@playwright/test';

/** "1'234.50" -> 1234.5 */
export const money = (s: string) => Number(s.replace(/[^\d.-]/g, ''));

/** New-offer wizard (/projects/offerRequest): Application, Indicative Offer, Shipping Details. */
export class OfferWizard {
  constructor(readonly page: Page) {}

  /** Google's route warning stacks over the wizard buttons; route lookup has its own test, so clicks pass through warnings here. */
  async clickThroughWarnings() {
    const pane = '.cdk-overlay-pane:has(.toast--warning)';
    await this.page.addStyleTag({ content: `${pane}, ${pane} * { pointer-events: none !important; }` });
  }

  async application(opts: { application: string; subName: string; customer: string; objects?: number }) {
    const p = this.page;
    await this.clickThroughWarnings();
    await p.getByRole('combobox', { name: 'Application' }).click();
    await p.getByRole('option', { name: opts.application, exact: true }).click();
    // The combobox takes its picked value as its name.
    await expect(p.getByRole('combobox', { name: opts.application, exact: true })).toBeVisible();
    await p.getByRole('combobox', { name: 'Lead source' }).click();
    await p.getByRole('listbox', { name: 'Lead source' }).getByRole('option').first().click();
    await p.keyboard.press('Escape');
    await expect(p.getByRole('listbox', { name: 'Lead source' })).toBeHidden();
    await p.getByRole('textbox', { name: 'Postcode' }).fill('5242');
    await p.getByRole('textbox', { name: 'City' }).fill('Lupfig');
    await p.getByRole('textbox', { name: 'Name (max. 35 characters)' }).fill(opts.subName);
    await p.getByRole('textbox', { name: 'Street' }).fill('QA Teststrasse');
    await p.getByRole('textbox', { name: 'Nr.' }).fill('1');
    await p.getByRole('combobox', { name: 'Project customer' }).fill(opts.customer);
    await p.getByRole('option', { name: opts.customer }).first().click();
    for (let i = 1; i < (opts.objects ?? 1); i++) await p.locator('mat-icon', { hasText: /^\s*add_circle\s*$/ }).first().click();
    await p.getByRole('tabpanel').filter({ has: p.getByRole('combobox', { name: 'Project customer' }) }).getByRole('button', { name: 'next' }).click();
    // Test projects share one address, so the duplicate-address warning is expected.
    const dup = p.getByRole('dialog', { name: 'Are you sure?' });
    await dup.getByRole('button', { name: 'OK' }).click({ timeout: 5_000 }).catch(() => {});
    await expect(p.getByRole('tab', { name: 'Indicative Offer', selected: true })).toBeVisible();
    await expect(p.getByRole('row', { name: /^Subtotal Object A/ })).toBeVisible();
  }

  async toShipping(customer: string) {
    const p = this.page;
    await p.getByRole('tabpanel', { name: 'Indicative Offer' }).getByRole('button', { name: 'next' }).click();
    await expect(p.getByRole('tab', { name: 'Shipping Details', selected: true })).toBeVisible();
    const billing = p.getByRole('combobox', { name: 'Project billing address' });
    if (!(await billing.inputValue())) {
      await billing.fill(customer);
      await p.getByRole('option', { name: customer }).first().click();
    }
  }

  /** Totals block under the objects: label, currency, amount in separate cells. */
  private infoRow = (label: string | RegExp) => this.page.locator('.info-row').filter({ hasText: label }).first();

  async total(label: 'Total net (without VAT)' | 'Total incl. VAT') {
    return money(await this.infoRow(label).locator(':scope > div').nth(2).innerText());
  }

  async vat() {
    const cells = this.infoRow(/^\s*VAT/).locator(':scope > div');
    return { rate: money(await cells.nth(2).innerText()), amount: money(await cells.nth(5).innerText()) };
  }
}
