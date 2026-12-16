import { Api } from '../api';
import { abacusOffice, Customer, qaCustomer } from './refs';

export const PHASES = ['offered', 'ordered', 'detailPlanning', 'production', 'commissioning'] as const;

export interface SalesRegion { _id: string; name: string; zip: string; country: string }

export const salesRegions = (api: Api) => api.must<SalesRegion[]>('GET', 'salesRegionsByCountry');
export const zipsOf = (r: SalesRegion) => String(r.zip ?? '').split(/[\s,]+/).filter(Boolean);

/**
 * Construction projects can't be deleted or closed through the API, so each worker reuses one
 * "QA Suite Construction <n>" project instead of leaving a new row on the board every run.
 */
export async function suiteConstructionProject(api: Api, slot: number): Promise<{ _id: string; name: string }> {
  const name = `QA Suite Construction ${slot}`;
  for (const phase of PHASES) {
    const r = await api.must<{ projects: any[] }>('GET', `constructionProjects?phase=${phase}&limit=0&search=${encodeURIComponent(name)}`);
    const p = r.projects.find((x) => x.name === name);
    if (p) return p;
  }
  const customer = await qaCustomer(api);
  return api.must('POST', 'constructionProject', { name, customer: customer._id, projectAddress: { zip: '5242', town: 'Lupfig', streetNr: 'QA Teststrasse 1' } });
}

/** Address and fields as the opportunity form saves them. Street is unique so the duplicate check sees only this one. */
export async function createOpportunity(api: Api, subName: string, customer?: Customer) {
  const cu = customer ?? (await qaCustomer(api));
  return api.must<any>('POST', 'opportunity', {
    subName,
    postcode: '5242',
    town: 'Lupfig',
    street: subName,
    nr: '1',
    status: '1',
    multiCustomers: [{ customer: cu._id }],
    officeAbacus: (await abacusOffice(api)).abacusOffice,
    employee: api.claims._id,
  });
}
