import { Api } from '../api';

// Reference data per tenant token, read once per worker.
const cache = new WeakMap<Api, Map<string, Promise<any>>>();

function once<T>(api: Api, key: string, load: () => Promise<T>): Promise<T> {
  if (!cache.has(api)) cache.set(api, new Map());
  const m = cache.get(api)!;
  if (!m.has(key)) m.set(key, load());
  return m.get(key)!;
}

export interface Customer {
  _id: string;
  name: string;
  creditCheckStatus: 'GREEN' | 'YELLOW' | 'RED' | null;
  inactive?: boolean;
  blacklisted?: boolean;
  contacts?: unknown[];
}

export function customers(api: Api): Promise<Customer[]> {
  return once(api, 'customers', async () => {
    const r = await api.must<{ customers: Customer[] }>('GET', 'customersByQuery?page=1&limit=1000');
    return r.customers ?? [];
  });
}

/** A QA customer that can order on account: not RED, not inactive, not blacklisted. */
export async function qaCustomer(api: Api): Promise<Customer> {
  const usable = (await customers(api)).filter((c) => c.creditCheckStatus !== 'RED' && !c.inactive && !c.blacklisted);
  const qa = usable.filter((c) => /^QA /.test(c.name ?? ''));
  const pick = qa.find((c) => c.contacts?.length) ?? qa[0];
  if (!pick) throw new Error('no usable "QA ..." customer in this tenant');
  return pick;
}

export function costUnit(api: Api, prefix = 'WL'): Promise<{ _id: string; prefix: string }> {
  return once(api, `costUnit:${prefix}`, async () => {
    const all = await api.must<any[]>('GET', 'costUnits');
    const cu = all.find((c) => c.prefix === prefix);
    if (!cu) throw new Error(`cost unit ${prefix} missing; have ${all.map((c) => c.prefix).join(',')}`);
    return cu;
  });
}

export function heaters(api: Api): Promise<any[]> {
  return once(api, 'heaters', () => api.must<any[]>('GET', 'heaters'));
}

/** The tenant's first Abacus office and its warm-air cost unit, as the offer wizard stores them (fields only, no sync). */
export function abacusOffice(api: Api): Promise<{ abacusOffice: string; abacusCostUnit?: number }> {
  return once(api, 'abacusOffice', async () => {
    const [o] = await api.must<any[]>('GET', 'costUnitOffices');
    if (!o) return {} as any;
    const cu = (o.costUnits ?? []).find((c: any) => c.name?.en === 'Warm Air') ?? o.costUnits?.[0];
    return { abacusOffice: o._id, abacusCostUnit: cu?.abacusId };
  });
}
