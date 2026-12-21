import { test, expect } from '../../src/fixtures';
import { sessionFor } from '../../src/auth';
import { ROLES, Role } from '../../src/env';
import { Api } from '../../src/api';
import { ACCOUNT_ROLE, MENU, PROBES } from '../../src/roleMatrix';

const trueKeys = (o: Record<string, unknown> = {}) => Object.keys(o).filter((k) => o[k] === true).sort();

function needLogin(role: Role) {
  const s = sessionFor(role);
  test.skip(s.status !== 'ok', `${role} cannot log in (${s.detail ?? s.status}), see the health project`);
}

async function runProbes(api: Api, roleId: number) {
  let sent = 0;
  for (const p of PROBES) {
    const denied = p.deny ? p.deny.includes(roleId) : !p.allow!.includes(roleId);
    if (!denied && !p.safeWhenAllowed) continue;
    const r = await api.call(p.method, p.path, p.body);
    sent++;
    if (!denied) {
      if (p.allow) expect.soft(r.status, `${p.name}: role ${roleId} is allowed`).not.toBe(403);
    } else if (!p.known) {
      expect.soft(r.status, `${p.name}: role ${roleId} must get 403`).toBe(403);
    } else if (r.status === 403) {
      expect.soft(r.status, `${p.name}: known bug looks fixed for role ${roleId}, remove its 'known' mark`).not.toBe(403);
    } else {
      test.info().annotations.push({ type: 'known bug', description: `${p.name} (role ${roleId} got ${r.status}): ${p.known}` });
    }
  }
  expect(sent).toBeGreaterThan(0);
}

test.describe('roles', () => {
  test('menu permissions match the agreed table @smoke', { annotation: { type: 'description', description: 'Reads the menu permissions saved for every role on staging and compares them with the agreed role table. It passes only if no role has lost a menu, gained a menu, or has a menu that is not in the table.' } }, async ({ as }) => {
    const cfg = await (await as('super_user')).must<any>('GET', 'config');
    const diff: string[] = [];
    for (const [roleId, menus] of Object.entries<Record<string, boolean>>(cfg.menuPermissions)) {
      const has = new Set(trueKeys(menus));
      for (const [key, roles] of Object.entries(MENU)) {
        const want = roles.includes(Number(roleId));
        if (has.has(key) !== want) diff.push(`role ${roleId} ${want ? 'lost' : 'gained'} ${key}`);
        has.delete(key);
      }
      for (const key of has) diff.push(`role ${roleId} has new menu ${key}`);
    }
    expect(diff).toEqual([]);
  });

  for (const role of ROLES) {
    test(`${role} has role ${ACCOUNT_ROLE[role]} and its menus in the token`, { annotation: { type: 'description', description: `The ${role} login signs in and must have role number ${ACCOUNT_ROLE[role]}, and the menus it is given at login must be exactly the ones the agreed role table lists for that role. Skipped if the ${role} login does not work on staging.` } }, async ({ as }) => {
      needLogin(role);
      const api = await as(role);
      expect(api.claims.roleId).toBe(ACCOUNT_ROLE[role]);
      const want = Object.keys(MENU).filter((k) => MENU[k].includes(api.claims.roleId)).sort();
      expect(trueKeys(api.claims.menuPermissions)).toEqual(want);
    });

    test(`${role} gets 403 on routes its role may not use`, { annotation: { type: 'description', description: `Signed in as ${role}, the test tries a list of protected actions (for example creating a heater, silo or user, deleting a manufacturer, undoing a delivery note, changing two-factor settings), aimed at records that do not exist so nothing changes. Every action the ${role} role is not allowed must be refused as forbidden (403) and allowed ones must not be; open known bugs are noted instead of failing the test.` } }, async ({ as }) => {
      needLogin(role);
      const api = await as(role);
      await runProbes(api, api.claims.roleId);
    });
  }

  test('super_user switched into SET acts as admin (role 2)', { annotation: { type: 'description', description: 'The super user switched into the SET tenant must act as an administrator (role 2), and the same list of protected actions must be allowed or refused exactly as for an administrator.' } }, async ({ tenant }) => {
    const api = await tenant('SET');
    expect(api.claims.roleId).toBe(2);
    await runProbes(api, 2);
  });
});
