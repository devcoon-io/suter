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
  test('menu permissions match the agreed table @smoke', async ({ as }) => {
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
    test(`${role} has role ${ACCOUNT_ROLE[role]} and its menus in the token`, async ({ as }) => {
      needLogin(role);
      const api = await as(role);
      expect(api.claims.roleId).toBe(ACCOUNT_ROLE[role]);
      const want = Object.keys(MENU).filter((k) => MENU[k].includes(api.claims.roleId)).sort();
      expect(trueKeys(api.claims.menuPermissions)).toEqual(want);
    });

    test(`${role} gets 403 on routes its role may not use`, async ({ as }) => {
      needLogin(role);
      const api = await as(role);
      await runProbes(api, api.claims.roleId);
    });
  }

  test('super_user switched into SET acts as admin (role 2)', async ({ tenant }) => {
    const api = await tenant('SET');
    expect(api.claims.roleId).toBe(2);
    await runProbes(api, 2);
  });
});
