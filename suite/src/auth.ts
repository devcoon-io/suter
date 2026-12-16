import * as fs from 'fs';
import { request as pwRequest } from '@playwright/test';
import { API_URL, AUTH_DIR, Role, SESSIONS_FILE, credentials } from './env';
import { decodeJwt } from './api';
import { totp } from './totp';

export type LoginStatus = 'ok' | 'expired' | '2fa-setup' | '2fa-required' | 'invalid' | 'error';

export interface RoleSession {
  role: Role;
  status: LoginStatus;
  token?: string;
  roleId?: number;
  companyId?: string;
  ms: number;
  detail?: string;
}

/**
 * Logs one role in through POST /api/login and classifies the answer.
 * Response bodies are never logged: an expired account's 401 carries a password reset token.
 */
export async function loginRole(role: Role): Promise<RoleSession> {
  const { username, password, totpSecret } = credentials(role);
  const ctx = await pwRequest.newContext();
  const t0 = Date.now();
  try {
    const res = await ctx.post(`${API_URL}/login`, { data: { username, password }, failOnStatusCode: false });
    const status = res.status();
    let body: any = null;
    try {
      body = await res.json();
    } catch {}
    const ms = () => Date.now() - t0;

    if (status === 401) {
      const expired = body && typeof body === 'object' && 'username' in body && 'token' in body;
      return { role, status: expired ? 'expired' : 'invalid', ms: ms(), detail: expired ? 'password expired' : 'credentials rejected' };
    }
    if (status !== 200 || !body) return { role, status: 'error', ms: ms(), detail: `POST /api/login -> ${status}` };

    if (body.pendingToken) {
      if (!totpSecret) return { role, status: '2fa-required', ms: ms(), detail: '2FA on, no TOTP secret in .env' };
      const v = await ctx.post(`${API_URL}/totp-validate`, {
        data: { token: totp(totpSecret), trustDevice: false, pendingToken: body.pendingToken },
        failOnStatusCode: false,
      });
      const vb: any = await v.json().catch(() => null);
      if (!vb?.valid || !vb.jwtToken) return { role, status: '2fa-required', ms: ms(), detail: 'TOTP code rejected' };
      return withClaims({ role, status: 'ok', token: vb.jwtToken, ms: ms() });
    }
    if (body.enforce2FV) return { role, status: '2fa-setup', ms: ms(), detail: '2FA enforced but not set up' };
    if (body.token) return withClaims({ role, status: 'ok', token: body.token, ms: ms() });
    return { role, status: 'error', ms: ms(), detail: 'login answered 200 without a token' };
  } finally {
    await ctx.dispose();
  }
}

function withClaims(s: RoleSession): RoleSession {
  const c = decodeJwt(s.token!);
  return { ...s, roleId: c.roleId, companyId: c.companyId };
}

export function saveSessions(sessions: RoleSession[]) {
  fs.mkdirSync(AUTH_DIR, { recursive: true, mode: 0o700 });
  fs.writeFileSync(SESSIONS_FILE, JSON.stringify(sessions, null, 2), { mode: 0o600 });
}

export function loadSessions(): RoleSession[] {
  if (!fs.existsSync(SESSIONS_FILE)) throw new Error('no sessions: global setup did not run');
  return JSON.parse(fs.readFileSync(SESSIONS_FILE, 'utf8'));
}

export function sessionFor(role: Role): RoleSession {
  const s = loadSessions().find((x) => x.role === role);
  if (!s) throw new Error(`no session for ${role}`);
  return s;
}
