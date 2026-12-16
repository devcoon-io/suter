import { Page } from '@playwright/test';
import { test, expect } from '../../src/fixtures';
import { createProject, deleteProject, nextState, setState } from '../../src/data/projects';
import { suiteConstructionProject } from '../../src/data/planning';

// Board columns share one template: section.kb-col with a title and a count.
const column = (page: Page, title: string) =>
  page.locator('section.kb-col').filter({ has: page.locator('.kb-col-title', { hasText: new RegExp(`^\\s*${title}\\s*$`) }) });

/** Search one board and wait for the column request it triggers. */
async function search(page: Page, text: string, path: RegExp) {
  const res = page.waitForResponse((r) => path.test(r.url()) && r.url().includes(encodeURIComponent(text).slice(0, 10)));
  await page.getByRole('textbox', { name: 'Search' }).fill(text);
  await res;
}

// Filters persist in localStorage; start every board test from none.
const clearBoardFilters = (page: Page) =>
  page.evaluate(() => Object.keys(localStorage).filter((k) => /^(kanban|construction)/.test(k)).forEach((k) => localStorage.removeItem(k)));

test.describe('planning boards (UI)', () => {
  test('construction board shows the project in the column of its phase and opens it', async ({ tenant, openAs, cleanup }, info) => {
    const api = await tenant('SET');
    const cp = await suiteConstructionProject(api, 10 + info.parallelIndex);
    await api.must('PUT', `constructionProject/${cp._id}/phase`, { phase: 'production' });
    cleanup('back to offered', () => api.must('PUT', `constructionProject/${cp._id}/phase`, { phase: 'offered' }));

    const page = await openAs('super_user', '/constructionBoard/board', { tenant: 'SET' });
    await clearBoardFilters(page);
    await page.reload();
    await search(page, cp.name, /constructionProjects\?/);
    const card = page.getByRole('link', { name: cp.name, exact: true });
    await expect(column(page, 'Production').getByRole('link', { name: cp.name, exact: true })).toBeVisible();
    await expect(column(page, 'Offer').getByRole('link', { name: cp.name, exact: true })).toHaveCount(0);
    await expect(card).toHaveCount(1);

    await card.click();
    await expect(page).toHaveURL(new RegExp(`/constructionBoard/board/${cp._id}`));
    await expect(page.getByText(cp.name).first()).toBeVisible();
  });

  test('kanban search finds a new project in Offered, and the Application filter survives a reload @smoke', async ({ tenant, openAs, uniq, cleanup }) => {
    const api = await tenant('SET');
    const name = uniq('Kanban');
    const p = await createProject(api, { subName: name });
    cleanup('delete project', () => deleteProject(api, p));

    const page = await openAs('super_user', '/projects/kanbanBoard', { tenant: 'SET' });
    await clearBoardFilters(page);
    await page.reload();
    await search(page, name, /projectsByStateByQuery\?state=offered/);
    const card = column(page, 'Offered').getByRole('link', { name: p.name });
    await expect(card).toBeVisible();
    await expect(column(page, 'Active').getByRole('link', { name: p.name })).toHaveCount(0);

    const pick = async (option: string) => {
      await page.getByRole('button', { name: /^Application(, \d+ selected)?$/ }).click();
      const menu = page.getByRole('dialog', { name: 'Application' });
      await menu.getByRole('checkbox', { name: option }).click();
      const res = page.waitForResponse((r) => /projectsByStateByQuery\?state=offered.*costUnits=/.test(r.url()));
      await menu.getByRole('button', { name: 'Apply' }).click();
      await res;
    };

    await pick('Hot Water');
    await expect(page).toHaveURL(/[?&]costUnit=/);
    await expect(card).toHaveCount(0);

    await page.reload();
    await expect(page).toHaveURL(/[?&]costUnit=/);
    await expect(page.getByRole('button', { name: 'Application, 1 selected' })).toBeVisible();

    await page.getByRole('button', { name: /^Application(, \d+ selected)?$/ }).click();
    const menu = page.getByRole('dialog', { name: 'Application' });
    await menu.getByRole('checkbox', { name: 'Hot Water' }).click();
    await menu.getByRole('checkbox', { name: 'Warm Air' }).click();
    const res = page.waitForResponse((r) => /projectsByStateByQuery\?state=offered.*costUnits=/.test(r.url()));
    await menu.getByRole('button', { name: 'Apply' }).click();
    await res;
    await search(page, name, /projectsByStateByQuery\?state=offered/);
    await expect(card).toBeVisible();
    await clearBoardFilters(page);
  });

  test('the Activities tab lists each state change with who made it', async ({ tenant, openAs, uniq, cleanup }) => {
    const api = await tenant('SET');
    let p = await createProject(api, { subName: uniq('Activity') });
    cleanup('delete project', () => deleteProject(api, p));
    p = await nextState(api, p, 'ordered');
    expect((await setState(api, p, 'offered')).status).toBe(200);
    const me = (await api.must<any>('GET', `user?id=${api.claims._id}`).catch(() => null))?.realName;

    const page = await openAs('super_user', `/projects/kanbanBoard/${p._id}?navItem=historyStates`, { tenant: 'SET' });
    const rows = page.getByRole('row');
    const forward = rows.filter({ hasText: 'State changed from Offered To Ordered' });
    const back = rows.filter({ hasText: 'State changed from Ordered To Offered' });
    await expect(forward).toHaveCount(1);
    await expect(back).toHaveCount(1);
    if (me) await expect(back.getByRole('heading')).toContainText(me);
  });

  test('a comment added on the project page is listed and found by the comment search', async ({ tenant, openAs, uniq, cleanup }) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('UiComment') });
    cleanup('delete project', () => deleteProject(api, p));
    // The form always sends a follow-up date, which books a to-do; delete those with the project.
    cleanup('delete to-dos', async () => {
      for (const t of await api.must<any[]>('GET', `toDoTasksForProject/${p._id}`)) await api.call('DELETE', `toDoTask/${t._id}`);
    });
    const subject = uniq('Note');

    const page = await openAs('super_user', `/projects/kanbanBoard/${p._id}?navItem=comments`, { tenant: 'SET' });
    await page.getByRole('textbox', { name: 'Subject' }).fill(subject);
    await page.getByRole('combobox', { name: 'Type*' }).click();
    await page.getByRole('option', { name: 'Site', exact: true }).click();
    await page.locator('.angular-editor-textarea').first().fill('QA site notes');
    const posted = page.waitForResponse((r) => r.request().method() === 'POST' && /\/api\/commentProject$/.test(r.url()));
    await page.getByRole('button', { name: 'add', exact: true }).click();
    const res = await posted;
    expect(res.status()).toBe(200);
    const comments = await api.must<any[]>('GET', `commentsForProject/${p._id}`);
    for (const c of comments) cleanup('delete comment', () => api.call('DELETE', `comment/${c._id}`));
    expect(comments.map((c) => [c.subject, c.type, c.project?._id ?? c.project])).toEqual([[subject, 'site', p._id]]);

    await expect(page.getByText(subject)).toBeVisible();
    await expect(page.getByText('QA site notes')).toBeVisible();
    await page.getByRole('textbox', { name: 'Search' }).fill(`${subject} none`);
    await expect(page.getByText('QA site notes')).toHaveCount(0);
    await page.getByRole('textbox', { name: 'Search' }).fill(subject);
    await expect(page.getByText('QA site notes')).toBeVisible();
  });
});
