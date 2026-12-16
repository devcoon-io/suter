import { Api } from '../api';
import { abacusOffice, costUnit, Customer, qaCustomer } from './refs';

export const FORWARD = ['offered', 'ordered', 'prepared', 'active', 'postProcessing', 'archived'] as const;
export type ProjectState = (typeof FORWARD)[number] | 'cancelled';

export interface Project {
  _id: string;
  name: string;
  state: ProjectState;
  [k: string]: any;
}

export interface NewProject {
  /** Sub name, normally from the uniq() fixture. */
  subName: string;
  customer?: Customer;
  costUnitPrefix?: string;
  /** Days from today; project runs startOffset .. startOffset + days. */
  startOffset?: number;
  days?: number;
  /** Walk the project forward to this state after creating it. */
  state?: ProjectState;
  /** Offered equipment lines on the proposal's object (what billing prices deliveries by). */
  equipments?: any[];
  /** "lat, lng" as the offer wizard geocodes it; what the projects map plots. */
  gps?: string;
}

const day = (offset: number) => {
  const d = new Date();
  d.setUTCHours(0, 0, 0, 0);
  d.setUTCDate(d.getUTCDate() + offset);
  return d;
};

const creditTerms = (c: Customer) =>
  c.creditCheckStatus === 'YELLOW'
    ? { onAccount: 'onAccount', projectCreditCheckStatus: 'YELLOW' }
    : { onAccount: 'noRestrictions', projectCreditCheckStatus: 'GREEN' };

/** Offered project with one object and a version-0 proposal, shaped like the offer wizard's. Never synced to Abacus. */
export async function createProject(api: Api, opts: NewProject): Promise<Project> {
  const customer = opts.customer ?? (await qaCustomer(api));
  const cu = await costUnit(api, opts.costUnitPrefix);
  const startDate = day(opts.startOffset ?? -2);
  const endDate = day((opts.startOffset ?? -2) + (opts.days ?? 30));
  const address = { prefix: cu.prefix, postcode: '5242', town: 'Lupfig', street: 'QA Teststrasse', nr: '1' };
  const employee = api.claims._id;

  const project = await api.must<Project>('POST', 'project', {
    ...address,
    name: `${cu.prefix} 5242 Lupfig, ${opts.subName}, QA Teststrasse 1`,
    subName: opts.subName,
    projectAddress: { town: address.town, streetNr: 'QA Teststrasse 1', zip: address.postcode },
    state: 'offered',
    startDate,
    endDate,
    customer: customer._id,
    billingAddress: customer._id,
    customerContact: null,
    billingContact: null,
    employee,
    costUnit: cu._id,
    dontUseAbacus: true,
    ...(await abacusOffice(api)),
    invoicingInterval: '15d',
    energyPayType: 'fixedPrice',
    opportunity: null,
    objects: [{ name: 'A', startDate, endDate, billingEndDate: endDate, location: {}, silos: [] }],
    ...creditTerms(customer),
    ...(opts.gps ? { gps: opts.gps } : {}),
  });

  await api.must('POST', 'proposal', {
    project: project._id,
    version: 0,
    date: new Date(),
    costUnit: cu._id,
    offerLanguage: 'de',
    currency: 'CHF',
    VAT: 8.1,
    discount: 0,
    customer: customer._id,
    billingAddress: customer._id,
    employee,
    startDate,
    endDate,
    objects: opts.equipments ? [{ name: 'A', equipments: opts.equipments }] : [],
  });

  return opts.state && opts.state !== 'offered' ? moveTo(api, project, opts.state) : project;
}

export const getProject = (api: Api, id: string) => api.must<Project>('GET', `project?id=${id}`);

/** One step, the way the project page's state button does it (projectChangeStateNext). */
export function nextState(api: Api, project: Project, state: ProjectState): Promise<Project> {
  return api.must<Project>('POST', 'projectChangeStateNext', {
    project: { _id: project._id, state: project.state },
    state,
    dontUseAbacus: true,
  });
}

/** Walk forward one state at a time from the current one to `target`. */
export async function moveTo(api: Api, project: Project, target: ProjectState): Promise<Project> {
  if (target === 'cancelled') {
    const r = await setState(api, project, 'cancelled');
    if (!r.ok) throw new Error(`cancel ${project.name} -> ${r.status}: ${JSON.stringify(r.json)?.slice(0, 200)}`);
    return r.json;
  }
  let p = project;
  for (let i = FORWARD.indexOf(p.state as any) + 1; i <= FORWARD.indexOf(target); i++) {
    p = await nextState(api, p, FORWARD[i]);
  }
  return p;
}

/** Direct jump (projectChangeState): back steps and cancel. Answers 409 PROJECT_HAS_EQUIPMENT while devices are on site. */
export function setState(api: Api, project: Project, state: ProjectState, comments = 'QA cleanup') {
  const deletedReason = { reason: 'other', comments };
  return api.call<Project>('POST', 'projectChangeState', {
    project: { _id: project._id, state: project.state, deletedReason },
    state,
  });
}

/** Hard delete with its proposals, deliveries, readings and billings. Only for projects this run created. */
export async function deleteProject(api: Api, project: Project) {
  if (!/^\w+ 5242 Lupfig, QA /.test(project.name)) throw new Error(`refusing to delete non-QA project ${project.name}`);
  await api.must('DELETE', `project/${project._id}`);
}
