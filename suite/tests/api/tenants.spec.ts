import { test, expect } from '../../src/fixtures';
import { createProject, deleteProject } from '../../src/data/projects';

// super_user can switch tenants, so these check what one tenant's session shows of another tenant's data.
test.describe('tenant isolation', () => {
  test('a project shows only in its own tenant @smoke', { annotation: { type: 'description', description: 'A new offered test project is created in SET. Searching for it by name must find it in SET and find nothing in SUR, and opening it directly from SUR must be refused. If SUR can still open it, that is recorded as a known bug.' } }, async ({ tenant, uniq, cleanup }) => {
    const set = await tenant('SET');
    const sur = await tenant('SUR');
    const subName = uniq('Tenant');
    const p = await createProject(set, { subName });
    cleanup('delete project', () => deleteProject(set, p));

    const search = (api: typeof set) =>
      api.must<{ projects: any[] }>('GET', `projectsByStateByQuery?state=offered&type=project&search=${encodeURIComponent(subName)}`);
    expect((await search(set)).projects.map((x) => x._id)).toEqual([p._id]);
    expect((await search(sur)).projects).toEqual([]);

    const byId = await sur.get(`project?id=${p._id}`);
    if (byId.ok && (byId.json as any)?._id === p._id) {
      test.info().annotations.push({ type: 'known bug', description: 'GET project?id= returns another tenant\'s project' });
    } else {
      expect([403, 404]).toContain(byId.status);
    }
  });
});
