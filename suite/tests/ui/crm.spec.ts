import { Page } from '@playwright/test';
import { test, expect } from '../../src/fixtures';
import { qaCustomer } from '../../src/data/refs';

function recordWrites(page: Page) {
  const writes: string[] = [];
  page.on('request', (r) => { if (r.method() !== 'GET' && r.url().includes('/api/')) writes.push(`${r.method()} ${new URL(r.url()).pathname}`); });
  return writes;
}

// Comments and opportunities are plain records: no mail, Abacus or ownCloud.
test.describe('CRM (UI)', () => {
  test('customer search finds the customer and opens its page @smoke', async ({ tenant, openAs }) => {
    const api = await tenant('SET');
    const customer = await qaCustomer(api);
    const page = await openAs('super_user', '/customers', { tenant: 'SET' });
    await page.getByRole('textbox', { name: 'Search' }).fill(customer.name);
    const link = page.getByRole('link', { name: customer.name, exact: true });
    await expect(link).toBeVisible();
    await link.click();
    await expect(page).toHaveURL(new RegExp(`/customers/view/${customer._id}`));
    await expect(page.getByRole('heading', { level: 2, name: customer.name })).toBeVisible();
  });

  // Also sets the customer's follow-up date; the test keeps the one the form proposes.
  test('comment is added to a customer and found by its subject', async ({ tenant, openAs, uniq, cleanup }) => {
    const api = await tenant('SET');
    const customer = await qaCustomer(api);
    const subject = uniq('Comment');
    const page = await openAs('super_user', `/customers/view/${customer._id}?tenant=SET&tab=comments`, { tenant: 'SET' });
    const writes = recordWrites(page);

    await page.getByRole('textbox', { name: 'Subject' }).fill(subject);
    await page.getByRole('combobox', { name: 'Type*' }).click();
    await page.getByRole('option', { name: 'Phone' }).click();
    await page.locator('.angular-editor-textarea').first().fill('QA call notes');
    await expect(page.getByRole('textbox', { name: 'Follow-up date' })).not.toBeEmpty();
    const posted = page.waitForResponse((r) => r.request().method() === 'POST' && /\/api\/comment$/.test(r.url()));
    await page.getByRole('button', { name: 'add', exact: true }).click();
    const comment = await (await posted).json();
    cleanup('delete comment', () => api.must('DELETE', `comment/${comment._id}`));
    expect(comment).toMatchObject({ subject, type: 'phone', customer: customer._id });

    await page.getByRole('textbox', { name: 'Search' }).fill(subject);
    await expect(page.getByText(subject)).toBeVisible();
    await expect(page.getByText('QA call notes')).toBeVisible();
    expect(writes).toEqual(['POST /api/comment']);
  });

  test('opportunity is created, listed and opened @smoke', async ({ tenant, openAs, uniq, cleanup }) => {
    const api = await tenant('SET');
    const customer = await qaCustomer(api);
    const name = uniq('Opportunity');
    const page = await openAs('super_user', '/projects/opportunities/opportunity/create/new', { tenant: 'SET' });
    const writes = recordWrites(page);

    await page.getByRole('combobox', { name: 'Application' }).click();
    await page.getByRole('option', { name: 'Warm Air', exact: true }).click();
    await expect(page.getByRole('combobox', { name: 'Warm Air', exact: true })).toBeVisible();
    await page.getByRole('combobox', { name: 'Lead source' }).click();
    await page.getByRole('listbox', { name: 'Lead source' }).getByRole('option').first().click();
    await page.keyboard.press('Escape');
    await page.getByRole('textbox', { name: 'Postcode' }).fill('5242');
    await page.getByRole('textbox', { name: 'City' }).fill('Lupfig');
    await page.getByRole('textbox', { name: 'Street' }).fill('QA Teststrasse');
    await page.getByRole('textbox', { name: 'Nr.' }).fill('1');
    await page.getByRole('textbox', { name: 'Name (max. 35 characters)' }).fill(name);
    await page.getByRole('combobox', { name: 'Project Contact' }).fill(customer.name);
    await page.getByRole('option', { name: customer.name }).first().click();
    // 0 % asks to archive the opportunity.
    await page.getByRole('combobox', { name: 'Status' }).click();
    await page.getByRole('option', { name: /^25%/ }).click();

    const created = page.waitForResponse((r) => r.request().method() === 'POST' && /\/api\/opportunity$/.test(r.url()));
    await page.getByRole('button', { name: 'save' }).click();
    // Test records share one address, so the duplicate-address warning is expected.
    await page.getByRole('dialog').getByRole('button', { name: /^(OK|Yes)$/ }).click({ timeout: 5_000 }).catch(() => {});
    const opp = await (await created).json();
    cleanup('delete opportunity', () => api.must('DELETE', `opportunity/${opp._id}`));
    await expect(page).toHaveURL(/\/projects\/opportunities(\?|$)/);

    await page.getByRole('textbox', { name: 'Search' }).fill(name);
    const link = page.getByRole('link', { name: new RegExp(name) });
    await expect(link).toBeVisible();
    await link.click();
    await expect(page).toHaveURL(new RegExp(`/opportunity/view/${opp._id}`));
    await expect(page.getByRole('heading', { name: new RegExp(name) })).toBeVisible();
    await expect(page.getByText('25% Rather not (Lead)')).toBeVisible();
    expect(writes.filter((w) => w !== 'PUT /api/opportunity')).toEqual(['POST /api/opportunity']);
  });
});
