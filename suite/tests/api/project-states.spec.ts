import { test, expect } from '../../src/fixtures';
import { createProject, deleteProject, FORWARD, getProject, nextState, setState } from '../../src/data/projects';
import { createNote, deliver, freeHeaters } from '../../src/data/devices';

test.describe('project states', () => {
  test('walks offered -> archived one step at a time @smoke', { annotation: { type: 'description', description: 'A new test project in SET is moved one step at a time from offered through ordered, prepared, active, post processing (invoicing) to archived. Every step must succeed, the original end date must be saved when the project reaches prepared, and the project must read back as archived at the end.' } }, async ({ tenant, uniq, cleanup }) => {
    const api = await tenant('SET');
    let p = await createProject(api, { subName: uniq('State') });
    cleanup('delete project', () => deleteProject(api, p));

    for (const state of FORWARD.slice(1)) {
      p = await nextState(api, p, state);
      expect(p.state).toBe(state);
      if (state === 'prepared') expect(p.initialEndDate, 'initialEndDate set on prepared').toBe(p.endDate);
    }
    expect((await getProject(api, p._id)).state).toBe('archived');
  });

  test('steps back and cancels freely while nothing is on site', { annotation: { type: 'description', description: 'An active test project in SET with no equipment on site is set back to prepared, then cancelled with a reason, then reopened as offered. Every change must succeed: the cancel must save the reason and a cancellation date, and reopening must clear that date again.' } }, async ({ tenant, uniq, cleanup }) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('State'), state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));

    const back = await setState(api, p, 'prepared');
    expect(back.status).toBe(200);
    expect(back.json.state).toBe('prepared');

    const cancelled = await setState(api, back.json, 'cancelled', 'QA reason');
    expect(cancelled.status).toBe(200);
    expect(cancelled.json).toMatchObject({ state: 'cancelled', deletedReason: { reason: 'other', comments: 'QA reason' } });
    expect(cancelled.json.dateOfDeletion).toBeTruthy();

    const reopened = await setState(api, cancelled.json, 'offered');
    expect(reopened.status).toBe(200);
    expect(reopened.json.state).toBe('offered');
    expect(reopened.json.dateOfDeletion).toBeNull();
  });

  test('refuses a state that does not exist', { annotation: { type: 'description', description: 'A new offered test project in SET is set to a made-up state ("banana"). The app must refuse it and the project must still be offered.' } }, async ({ tenant, uniq, cleanup }) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('State') });
    cleanup('delete project', () => deleteProject(api, p));

    const r = await setState(api, p, 'banana' as any);
    expect(r.ok).toBe(false);
    expect((await getProject(api, p._id)).state).toBe('offered');
  });

  test('back from postProcessing to active reopens final invoicing', { annotation: { type: 'description', description: 'A test project in post processing (the invoicing phase) is set back to active. This must succeed and the "final invoice done" mark must be cleared.' } }, async ({ tenant, uniq, cleanup }) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('State'), state: 'postProcessing' });
    cleanup('delete project', () => deleteProject(api, p));

    const r = await setState(api, p, 'active');
    expect(r.status).toBe(200);
    expect(r.json).toMatchObject({ state: 'active', finalInvoiceDone: false });
  });

  test('final invoice cannot be marked outside postProcessing or without an invoice', { annotation: { type: 'description', description: 'On an active test project, marking the final invoice as done must be refused with "not in the invoicing phase". After the project moves to post processing it must still be refused with "no invoice yet", because nothing has been invoiced, and the project must not be marked as final invoiced.' } }, async ({ tenant, uniq, cleanup }) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('State'), state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));

    const active = await api.put(`project/finalInvoiceDone/${p._id}`);
    expect(active.status).toBe(400);
    expect(active.json.message).toMatch(/not in the invoicing phase/);

    await nextState(api, p, 'postProcessing');
    const noBilling = await api.put(`project/finalInvoiceDone/${p._id}`);
    expect(noBilling.status).toBe(400);
    expect(noBilling.json.message).toMatch(/no invoice yet/);
    expect((await getProject(api, p._id)).finalInvoiceDone).not.toBe(true);
  });

  test('an open delivery note blocks stepping back', { annotation: { type: 'description', description: 'A delivery note for one free heater is created on an active test project but not approved. Setting the project back to prepared must be refused because it has equipment: nothing on site yet, but 1 open delivery.' } }, async ({ tenant, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('State'), state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));
    const [heater] = await freeHeaters(api, info.parallelIndex, 1);

    const c = await createNote(api, p, 'deliveries', 'heaters', [heater]);
    expect(c.note?.approval).not.toBe('approved');

    const r = await setState(api, p, 'prepared');
    expect(r.status).toBe(409);
    expect(r.json).toMatchObject({ code: 'PROJECT_HAS_EQUIPMENT', equipmentOnSite: false, openDeliveries: 1 });
  });

  test('equipment on site blocks cancel and a back step through the edit form', { annotation: { type: 'description', description: 'One free heater is delivered to an active test project. Cancelling the project must be refused because equipment is on site, saving the project as prepared through the edit form must also be refused, and the project must stay active.' } }, async ({ tenant, uniq, cleanup }, info) => {
    const api = await tenant('SET');
    const p = await createProject(api, { subName: uniq('State'), state: 'active' });
    cleanup('delete project', () => deleteProject(api, p));
    const [heater] = await freeHeaters(api, info.parallelIndex, 1);
    const note = await deliver(api, p, 'heaters', [heater]);
    cleanup('undo delivery', () => api.delete(`materialList/${note._id}/log`));

    const cancel = await setState(api, p, 'cancelled');
    expect(cancel.status).toBe(409);
    expect(cancel.json).toMatchObject({ code: 'PROJECT_HAS_EQUIPMENT', equipmentOnSite: true });

    const edit = await api.put('project', { _id: p._id, state: 'prepared' });
    expect(edit.status).toBe(409);
    expect((await getProject(api, p._id)).state).toBe('active');
  });
});
