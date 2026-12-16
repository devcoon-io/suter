import { APIRequestContext, APIResponse, request as pwRequest } from '@playwright/test';
import { API_URL, PROD_HOST } from './env';

export interface ApiResult<T = any> {
  status: number;
  ok: boolean;
  json: T;
  ms: number;
  headers: Record<string, string>;
}

function url(path: string): string {
  const full = path.startsWith('http') ? path : `${API_URL}/${path.replace(/^\/?(api\/)?/, '')}`;
  if (full.includes(PROD_HOST)) throw new Error('production URL refused');
  return full;
}

async function parse(res: APIResponse): Promise<any> {
  const text = await res.text();
  try {
    return text ? JSON.parse(text) : null;
  } catch {
    return text;
  }
}

/** Staging API as one signed-in user in one tenant (the tenant is inside the token). */
export class Api {
  constructor(private ctx: APIRequestContext, public token: string) {}

  static async create(token: string): Promise<Api> {
    return new Api(await pwRequest.newContext({ ignoreHTTPSErrors: false }), token);
  }

  get claims(): Record<string, any> {
    return decodeJwt(this.token);
  }

  async call<T = any>(method: 'GET' | 'POST' | 'PUT' | 'DELETE', path: string, data?: unknown): Promise<ApiResult<T>> {
    const t0 = Date.now();
    const res = await this.ctx.fetch(url(path), {
      method,
      data: data === undefined ? undefined : data,
      headers: {
        Authorization: `Bearer ${this.token}`,
        Accept: 'application/json',
        'Accept-Language': 'en',
        Pragma: 'no-cache',
      },
      failOnStatusCode: false,
      timeout: 60_000,
    });
    return { status: res.status(), ok: res.ok(), json: await parse(res), ms: Date.now() - t0, headers: res.headers() };
  }

  get<T = any>(path: string) {
    return this.call<T>('GET', path);
  }
  post<T = any>(path: string, data?: unknown) {
    return this.call<T>('POST', path, data ?? {});
  }
  put<T = any>(path: string, data?: unknown) {
    return this.call<T>('PUT', path, data ?? {});
  }
  delete<T = any>(path: string) {
    return this.call<T>('DELETE', path);
  }

  /** Same call, but fails the test with method, path and status when it is not 2xx. */
  async must<T = any>(method: 'GET' | 'POST' | 'PUT' | 'DELETE', path: string, data?: unknown): Promise<T> {
    const r = await this.call<T>(method, path, data);
    if (!r.ok) {
      const msg = typeof r.json === 'string' ? r.json : JSON.stringify(r.json)?.slice(0, 300);
      throw new Error(`${method} /api/${path.replace(/^\/?(api\/)?/, '')} -> ${r.status}: ${msg}`);
    }
    return r.json;
  }

  /** Token for another tenant of the same user (POST /api/reLogin). */
  async forTenant(companyId: string): Promise<Api> {
    const r = await this.must<{ token: string }>('POST', 'reLogin', { companyId });
    return new Api(this.ctx, r.token);
  }

  async dispose() {
    await this.ctx.dispose();
  }
}

export function decodeJwt(token: string): Record<string, any> {
  const part = token.split('.')[1] ?? '';
  return JSON.parse(Buffer.from(part, 'base64url').toString('utf8'));
}
