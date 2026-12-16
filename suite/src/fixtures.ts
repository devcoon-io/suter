import { test as base, expect, Page } from '@playwright/test';
import { Api } from './api';
import { sessionFor } from './auth';
import { BASE_URL, PROD_HOST, Role, Tenant, TOKEN_KEY } from './env';

export interface Company {
  _id: string;
  alias: string;
  name: string;
}

type WorkerFixtures = {
  /** API client for a role in its own default tenant. Fails if that role cannot log in. */
  as: (role: Role) => Promise<Api>;
  /** super_user API client switched into a tenant. */
  tenant: (alias: Tenant) => Promise<Api>;
  companies: Company[];
};

type TestFixtures = {
  /** Unique, 35-char-safe name for data this test creates. */
  uniq: (area: string) => string;
  /** Register an undo step; runs after the test even when it fails. */
  cleanup: (label: string, fn: () => Promise<unknown>) => void;
  /** Put a role's token into the browser before the app boots, then open a path. */
  openAs: (role: Role, path?: string, opts?: { tenant?: Tenant }) => Promise<Page>;
};

export const test = base.extend<TestFixtures, WorkerFixtures>({
  as: [
    async ({}, use) => {
      const cache = new Map<Role, Api>();
      await use(async (role) => {
        if (!cache.has(role)) {
          const s = sessionFor(role);
          if (s.status !== 'ok' || !s.token) throw new Error(`${role} cannot log in: ${s.detail ?? s.status}`);
          cache.set(role, await Api.create(s.token));
        }
        return cache.get(role)!;
      });
      for (const a of cache.values()) await a.dispose();
    },
    { scope: 'worker' },
  ],

  companies: [
    async ({ as }, use) => {
      const su = await as('super_user');
      await use(await su.must<Company[]>('GET', 'companies'));
    },
    { scope: 'worker' },
  ],

  tenant: [
    async ({ as, companies }, use) => {
      const cache = new Map<Tenant, Api>();
      await use(async (alias) => {
        if (!cache.has(alias)) {
          const c = companies.find((x) => x.alias?.toUpperCase() === alias);
          if (!c) throw new Error(`tenant ${alias} not in GET /api/companies`);
          cache.set(alias, await (await as('super_user')).forTenant(c._id));
        }
        return cache.get(alias)!;
      });
    },
    { scope: 'worker' },
  ],

  context: async ({ context }, use) => {
    await context.route((u) => u.hostname === PROD_HOST, (r) => r.abort());
    await use(context);
  },

  uniq: async ({}, use, info) => {
    let n = 0;
    await use((area) => {
      const stamp = (Date.now() % 1e9).toString(36) + (n++).toString(36);
      return `QA ${area} w${info.parallelIndex}${stamp}`.slice(0, 35);
    });
  },

  cleanup: async ({}, use, info) => {
    const steps: { label: string; fn: () => Promise<unknown> }[] = [];
    await use((label, fn) => steps.push({ label, fn }));
    const failed: string[] = [];
    for (const s of steps.reverse()) {
      try {
        await s.fn();
      } catch (e: any) {
        failed.push(`${s.label}: ${e?.message ?? e}`);
      }
    }
    if (failed.length) info.annotations.push({ type: 'cleanup-failed', description: failed.join(' | ') });
  },

  openAs: async ({ page, as, tenant }, use) => {
    await use(async (role, path = '/dashboard', opts = {}) => {
      const api = opts.tenant ? await tenant(opts.tenant) : await as(role);
      await page.addInitScript(([k, t]) => window.localStorage.setItem(k, t), [TOKEN_KEY, api.token] as const);
      await page.goto(BASE_URL + path);
      return page;
    });
  },
});

export { expect };
