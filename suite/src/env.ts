import * as path from 'path';
import * as dotenv from 'dotenv';

dotenv.config({ path: path.resolve(__dirname, '../../.env') });

// Staging only. Production is never a valid target for this suite.
export const BASE_URL = 'https://st.sutertechnologies.com';
export const API_URL = `${BASE_URL}/api`;
export const TOKEN_KEY = 'token-staging';
export const PROD_HOST = 'bt.sutertechnologies.com';

export const ROLES = [
  'super_user',
  'administrator',
  'key_user',
  'head_of_operations',
  'head_of_sales',
  'project_lead',
  'sales',
  'service_engineer',
  'mechanic',
  'supplier_user',
  'customer',
  'accounting',
] as const;
export type Role = (typeof ROLES)[number];

// DIV is a real customer tenant and is never tested.
export const TENANTS = ['SET', 'SUR', 'SUD', 'HAG', 'HKU', 'E4R', 'EBR'] as const;
export type Tenant = (typeof TENANTS)[number];

export function credentials(role: Role): { username: string; password: string; totpSecret?: string } {
  const key = role.toUpperCase();
  const username = process.env[`${key}_EMAIL`];
  const password = process.env[`${key}_PASSWORD`];
  if (!username || !password) throw new Error(`${key}_EMAIL / ${key}_PASSWORD missing in automation-tests/.env`);
  return { username, password, totpSecret: process.env[`${key}_TOTP_SECRET`] };
}

export const AUTH_DIR = path.resolve(__dirname, '../.auth');
export const SESSIONS_FILE = path.join(AUTH_DIR, 'sessions.json');
