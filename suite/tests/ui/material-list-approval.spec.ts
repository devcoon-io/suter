import { test, expect } from '../../src/fixtures';
import { createProject, deleteProject, getProject } from '../../src/data/projects';
import { createNote, deliveries, freeHeaters } from '../../src/data/devices';

test.describe('material list approval page', () => {
  test('a delivery note is confirmed and then approved from the approval page', { annotation: { type: 'description', description: 'Signs in as super user on tenant SET with a new active project that has an open delivery note for one free heater. Opens the Material list approval page searched by the project name: the row has Confirm but no Approve yet. Confirms (saving the dialog), then approves. Passes when the note goes to confirmed and then approved, the row leaves the list, and the heater is on the project\'s material list.' } }, async ({ tenant, openAs, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const name = uniq('Approval Page');
    const p = await createProject(api, { subName: name, state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));
    const [heater] = await freeHeaters(api, info.parallelIndex, 1);
    const { note } = await createNote(api, p, 'deliveries', 'heaters', [heater]);
    let approved = false;
    cleanup('remove note', () => api.delete(`materialList/${note!._id}${approved ? '/log' : ''}`));
    const approvalOf = async () => (await deliveries(api, p)).find((d) => d._id === note!._id)!.approval;

    const page = await openAs('super_user', `/projects/materialListApproval?searchInput=${encodeURIComponent(name)}`, { tenant: 'SET' });
    const row = page.getByRole('row').filter({ hasText: name });
    await expect(row).toHaveCount(1);
    await expect(row.getByRole('button', { name: 'approve proposal' })).toHaveCount(0);

    const sent: any[] = [];
    page.on('request', (r) => r.url().endsWith('/api/materialListApprove') && sent.push(r.postDataJSON().approval));
    await row.getByRole('button', { name: 'confirm proposal' }).click();
    await page.getByRole('dialog').getByRole('button', { name: /save/i }).click();
    await expect(row.getByRole('button', { name: 'approve proposal' })).toBeVisible();
    await expect.poll(approvalOf).toBe('done');

    const done = page.waitForResponse((r) => r.url().endsWith('/api/materialListApprove'));
    await row.getByRole('button', { name: 'approve proposal' }).click();
    expect((await done).ok()).toBe(true);
    approved = true;
    await expect(row).toHaveCount(0);
    expect(await approvalOf()).toBe('approved');
    expect(sent).toEqual(['done', 'approved']);
    expect((await getProject(api, p._id)).materialList?.heaters?.map((h: any) => h.heater?._id ?? h.heater)).toEqual([heater._id]);
  });
});
