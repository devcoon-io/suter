import { test, expect } from '../../src/fixtures';
import { Api } from '../../src/api';
import { costUnit } from '../../src/data/refs';
import { createProject, deleteProject, getProject, nextState, setState } from '../../src/data/projects';
import { createOpportunity, PHASES, salesRegions, suiteConstructionProject, zipsOf } from '../../src/data/planning';

const enc = encodeURIComponent;

async function regionsFor(api: Api, zip: string) {
  const all = await salesRegions(api);
  const inZip = all.find((r) => zipsOf(r).includes(zip));
  const other = all.find((r) => !zipsOf(r).includes(zip));
  if (!inZip || !other) throw new Error(`need one sales region with ${zip} and one without; have ${all.map((r) => r.name)}`);
  return { inZip, other };
}

// Construction projects send no mail and never reach Abacus or ownCloud.
test.describe.serial('construction board (API)', () => {
  const site = { startDate: new Date(Date.now() - 86_400_000), endDate: new Date(Date.now() + 30 * 86_400_000), projectAddress: { zip: '5242', town: 'Lupfig', streetNr: 'QA Teststrasse 1' } };
  const column = async (api: Api, phase: string, name: string, extra = '') =>
    (await api.must<{ projects: any[] }>('GET', `constructionProjects?phase=${phase}&limit=0&search=${enc(name)}${extra}`)).projects.filter((p) => p.name === name);

  test('a project moves through every phase and shows in one board column at a time @smoke', async ({ tenant, cleanup }, info) => {
    const api = await tenant('SET');
    const cp = await suiteConstructionProject(api, info.parallelIndex);
    cleanup('back to offered', () => api.must('PUT', `constructionProject/${cp._id}/phase`, { phase: 'offered' }));
    await api.must('PUT', `constructionProject/${cp._id}`, site);

    for (const phase of PHASES) {
      expect(await api.must('PUT', `constructionProject/${cp._id}/phase`, { phase })).toMatchObject({ phase });
      for (const col of PHASES) expect(await column(api, col, cp.name), `${cp.name} in ${col} while ${phase}`).toHaveLength(col === phase ? 1 : 0);
      if (phase === 'ordered') {
        const p = await api.must<any>('GET', `constructionProject/${cp._id}`);
        expect(Date.now() - new Date(p.orderedDate).getTime(), 'orderedDate set when ordered').toBeLessThan(60_000);
      }
    }
    expect((await api.call('PUT', `constructionProject/${cp._id}/phase`, { phase: 'done' })).status).toBe(400);
    expect((await api.call('GET', 'constructionProjects?phase=done')).status).toBe(400);
  });

  test('the first project manager in the team is the one the board shows and filters by', async ({ tenant, cleanup }, info) => {
    const api = await tenant('SET');
    const cp = await suiteConstructionProject(api, info.parallelIndex);
    const me = api.claims._id;
    const other = (await api.must<any[]>('GET', 'users')).find((u) => u._id !== me && u.active)?._id;
    cleanup('clear team', () => api.must('PUT', `constructionProject/${cp._id}/team`, { team: [] }));

    const team = await api.must<any[]>('PUT', `constructionProject/${cp._id}/team`, {
      team: [{ role: 'supplyChain', user: other }, { role: 'projectManager', user: me }, { role: 'nobody', user: other }],
    });
    expect(team.map((m) => m.role).sort(), 'unknown roles are dropped').toEqual(['projectManager', 'supplyChain']);
    expect((await api.must<any>('GET', `constructionProject/${cp._id}`)).employee._id).toBe(me);

    const [row] = await column(api, 'offered', cp.name, `&employee=${me}`);
    expect(row?.employee?._id, 'listed under its project manager').toBe(me);
    expect(await column(api, 'offered', cp.name, `&employee=${other}`)).toHaveLength(0);
    expect((await api.call('PUT', `constructionProject/${cp._id}/team`, { team: 'x' })).status).toBe(400);
  });

  test('the sales region comes from the site zip and filters the board', async ({ tenant }, info) => {
    const api = await tenant('SET');
    const cp = await suiteConstructionProject(api, info.parallelIndex);
    await api.must('PUT', `constructionProject/${cp._id}`, site);
    const { inZip, other } = await regionsFor(api, '5242');

    const [row] = await column(api, 'offered', cp.name, `&salesRegions=${enc(inZip.name)}`);
    expect(row, `${cp.name} under region ${inZip.name}`).toBeTruthy();
    expect(row.salesRegion).toBeTruthy();
    expect(await column(api, 'offered', cp.name, `&salesRegions=${enc(other.name)}`)).toHaveLength(0);
  });

  test('a project needs a name and a customer', async ({ tenant }) => {
    const api = await tenant('SET');
    expect((await api.call('POST', 'constructionProject', { name: 'QA no customer' })).status).toBe(400);
    expect((await api.call('POST', 'constructionProject', { customer: '5809e2045125821091a1643c' })).status).toBe(400);
  });
});

// Opportunities and their comments are plain records: no mail, Abacus or ownCloud.
test.describe('opportunities (API)', () => {
  test('created, found, re-rated, archived, restored and deleted @smoke', async ({ tenant, uniq, cleanup }) => {
    const api = await tenant('SET');
    const name = uniq('Opp');
    const opp = await createOpportunity(api, name);
    cleanup('delete opportunity', () => api.must('DELETE', `opportunity/${opp._id}`));
    const active = async () => (await api.must<any>('GET', `opportunitiesByQuery?state=active&page=1&limit=10&search=${enc(name)}`)).opportunities.map((o: any) => o._id);

    expect(await active()).toEqual([opp._id]);
    expect((await api.must<any>('GET', `opportunityCheck?postcode=5242&town=Lupfig&street=${enc(name)}`)).totalCount, 'duplicate check sees it').toBe(1);
    expect((await api.must<any>('GET', `opportunityCheck?postcode=5242&town=Lupfig&street=${enc(name + ' x')}`)).totalCount).toBe(0);

    expect(await api.must('PUT', 'opportunity', { _id: opp._id, status: '3' })).toMatchObject({ status: '3' });

    const cancelled = await api.must<any>('PUT', 'opportunity', { _id: opp._id, state: 'cancelled', deletedReason: { reason: 'other', comments: 'QA' } });
    expect(cancelled.dateOfDeletion, 'archive date set').toBeTruthy();
    expect(await active()).toEqual([]);

    const restored = await api.must<any>('PUT', 'opportunity', { _id: opp._id, state: 'active' });
    expect(restored.dateOfDeletion).toBeNull();
    expect(await active()).toEqual([opp._id]);

    await api.must('DELETE', `opportunity/${opp._id}`);
    expect(await api.must('GET', `opportunity?id=${opp._id}`)).toBeFalsy();
    expect(await active()).toEqual([]);
  });

  test('comments on an opportunity are listed, searched, edited and deleted', async ({ tenant, uniq, cleanup }) => {
    const api = await tenant('SET');
    const opp = await createOpportunity(api, uniq('OppCmt'));
    cleanup('delete opportunity', () => api.must('DELETE', `opportunity/${opp._id}`));
    const subject = uniq('Subject');

    const saved = await api.must<any>('POST', 'commentOpportunity', { comment: { subject, type: 'phone', text: 'QA first', opportunity: opp._id, eventDate: new Date() } });
    const id = saved.comments.at(-1)?._id ?? saved.comments.at(-1);
    cleanup('delete comment', () => api.call('DELETE', `comment/${id}`));
    const list = (q = '') => api.must<any[]>('GET', `commentsForOpportunity/${opp._id}${q}`);

    expect((await list()).map((c) => c._id)).toEqual([id]);
    expect(await list(`?search=${enc(subject)}`)).toHaveLength(1);
    expect(await list(`?search=${enc(subject + 'zz')}`)).toHaveLength(0);

    expect(await api.must('PUT', 'comment', { _id: id, text: 'QA edited' })).toMatchObject({ text: 'QA edited' });
    expect((await list())[0].text).toBe('QA edited');

    await api.must('DELETE', `comment/${id}`);
    expect(await list()).toEqual([]);
    const left = (await api.must<any>('GET', `opportunity?id=${opp._id}`)).comments ?? [];
    if (left.length) test.info().annotations.push({ type: 'known gap', description: 'deleting a comment leaves its id in opportunity.comments' });
  });
});

test.describe('project planning (API)', () => {
  test('a project comment is listed and filtered; with a follow-up date it also books a to-do', async ({ tenant, uniq, cleanup }) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('Comment') });
    cleanup('delete project', () => deleteProject(api, p));
    const subject = uniq('Subject');

    const saved = await api.must<any>('POST', 'commentProject', { comment: { subject, type: 'site', text: 'QA site visit', project: p._id, eventDate: new Date() } });
    const id = saved.comments.at(-1)?._id ?? saved.comments.at(-1);
    cleanup('delete comment', () => api.call('DELETE', `comment/${id}`));
    const list = (q = '') => api.must<any[]>('GET', `commentsForProject/${p._id}${q}`);
    expect((await list()).map((c) => [c._id, c.subject, c.type])).toEqual([[id, subject, 'site']]);
    expect(await list('?types=site')).toHaveLength(1);
    expect(await list('?types=phone')).toHaveLength(0);
    expect(await api.must<any[]>('GET', `toDoTasksForProject/${p._id}`), 'no follow-up, no to-do').toHaveLength(0);

    const follow = new Date(Date.now() + 7 * 86_400_000);
    follow.setUTCHours(0, 0, 0, 0);
    const second = await api.must<any>('POST', 'commentProject', {
      comment: { subject: `${subject} 2`, type: 'phone', text: 'QA call back', project: p._id, eventDate: new Date() },
      followUpDate: follow,
      employee: api.claims._id,
    });
    const id2 = second.comments.at(-1)?._id ?? second.comments.at(-1);
    cleanup('delete comment 2', () => api.call('DELETE', `comment/${id2}`));
    const tasks = await api.must<any[]>('GET', `toDoTasksForProject/${p._id}`);
    for (const t of tasks) cleanup('delete to-do', () => api.call('DELETE', `toDoTask/${t._id}`));
    expect(tasks.map((t) => [new Date(t.date).getTime(), t.description])).toEqual([[follow.getTime(), 'QA call back']]);
    expect(new Date((await getProject(api, p._id)).followUpDate).getTime(), 'project follow-up date').toBe(follow.getTime());
    expect(await list('?sort=newest').then((l) => l.map((c) => c._id))).toEqual([id2, id]);
  });

  test('state changes are written to the project activity history', async ({ tenant, uniq, cleanup }) => {
    const api = await tenant('SET');
    let p = await createProject(api, { subName: uniq('History') });
    cleanup('delete project', () => deleteProject(api, p));

    p = await nextState(api, p, 'ordered');
    const back = await setState(api, p, 'offered');
    expect(back.status).toBe(200);

    const history = await api.must<any[]>('GET', `projectHistoryStates?id=${p._id}`);
    const states = history.filter((h) => h.group === 'state').map((h) => [h.from, h.to, h.user?._id]);
    expect(states).toEqual([
      ['offered', 'ordered', api.claims._id],
      ['ordered', 'offered', api.claims._id],
    ]);
  });

  test('the board column search and its application and region filters find the project', async ({ tenant, uniq, cleanup }) => {
    const api = await tenant('SET');
    const name = uniq('Board');
    const p = await createProject(api, { subName: name });
    cleanup('delete project', () => deleteProject(api, p));
    const wl = await costUnit(api, 'WL');
    const en = await costUnit(api, 'EN');
    const { inZip, other } = await regionsFor(api, '5242');
    const ids = async (q: string) =>
      (await api.must<any>('GET', `projectsByStateByQuery?state=offered&page=1&limit=20&order=startDate&search=${enc(name)}${q}`)).projects.map((x: any) => x._id);

    expect(await ids('')).toEqual([p._id]);
    expect(await ids(`&costUnits=${wl._id}`)).toEqual([p._id]);
    expect(await ids(`&costUnits=${en._id}`)).toEqual([]);
    expect(await ids(`&salesRegions=${enc(inZip.name)}`)).toEqual([p._id]);
    expect(await ids(`&salesRegions=${enc(other.name)}`)).toEqual([]);
    expect(await ids(''), 'not in another column').toHaveLength(1);
    expect((await api.must<any>('GET', `projectsByStateByQuery?state=active&page=1&limit=20&search=${enc(name)}`)).projects).toEqual([]);
  });

  test('only projects with a GPS position and the chosen application are on the map', async ({ tenant, uniq, cleanup }) => {
    const api = await tenant('SET');
    const withGps = await createProject(api, { subName: uniq('Map'), gps: '47.4417, 8.2048' });
    cleanup('delete project', () => deleteProject(api, withGps));
    const noGps = await createProject(api, { subName: uniq('NoMap') });
    cleanup('delete project 2', () => deleteProject(api, noGps));
    const wl = await costUnit(api, 'WL');
    const en = await costUnit(api, 'EN');

    const on = (await api.must<any[]>('GET', `projectsWithGPS?state=offered&costUnit=${wl._id}`)).map((x) => x._id);
    expect(on).toContain(withGps._id);
    expect(on).not.toContain(noGps._id);
    expect((await api.must<any[]>('GET', `projectsWithGPS?state=offered&costUnit=${en._id}`)).map((x) => x._id)).not.toContain(withGps._id);
    expect((await api.must<any[]>('GET', `projectsWithGPS?state=active&costUnit=${wl._id}`)).map((x) => x._id)).not.toContain(withGps._id);
  });
});
