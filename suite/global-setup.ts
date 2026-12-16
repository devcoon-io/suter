import { request } from '@playwright/test';
import { API_URL, ROLES } from './src/env';
import { assertDaytime } from './src/guards';
import { loginRole, saveSessions } from './src/auth';

export default async function globalSetup() {
  assertDaytime();

  const ctx = await request.newContext();
  let up = 0;
  for (let i = 0; i < 3 && up !== 401; i++) {
    up = (await ctx.get(`${API_URL}/company`, { failOnStatusCode: false, timeout: 20_000 }).catch(() => null))?.status() ?? 0;
    if (up !== 401) await new Promise((r) => setTimeout(r, 5_000));
  }
  await ctx.dispose();
  if (up !== 401) throw new Error(`Staging API is not answering (GET /api/company -> ${up || 'no response'}, expected 401).`);

  const sessions = await Promise.all(ROLES.map((r) => loginRole(r)));
  saveSessions(sessions);
  const line = sessions.map((s) => `${s.role}:${s.status}`).join('  ');
  console.log(`[setup] role logins  ${line}`);
  if (sessions.find((s) => s.role === 'super_user')?.status !== 'ok') {
    throw new Error('super_user cannot log in, nothing else can run.');
  }
}
