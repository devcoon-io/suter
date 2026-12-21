import { Role } from './env';

/** Role id each test account is meant to have (api config userRoles). */
export const ACCOUNT_ROLE: Record<Role, number> = {
  super_user: 1,
  administrator: 2,
  key_user: 3,
  head_of_operations: 7,
  head_of_sales: 8,
  project_lead: 9,
  sales: 10,
  service_engineer: 11,
  mechanic: 12,
  supplier_user: 14,
  customer: 6,
  accounting: 15,
};

/**
 * Sidebar menus per role id, as staging's Config.menuPermissions had them on 15 Dec 2026.
 * A change here is a product decision: update this table only when it was meant.
 */
export const MENU: Record<string, number[]> = {
  admin: [1, 2, 3, 9],
  admin_alarmDLs: [1, 2, 3, 7, 9, 13],
  admin_company: [1, 2, 3],
  admin_costUnits: [1, 2, 3],
  admin_equipments: [1, 2, 3],
  admin_logs: [1, 2, 3, 7, 8, 9, 13],
  admin_marketPlace: [1, 2],
  admin_ownCloud: [1, 2, 3],
  admin_priceList: [1, 2, 3, 8, 10, 13],
  admin_storages: [1, 2, 3],
  admin_suppliers: [1, 2],
  admin_users: [1, 2, 3],
  commonProjects: [1, 2, 3, 7, 8, 9, 10, 11, 12, 13],
  commonProjects_ashesTour: [1, 2, 3, 7, 9, 12, 13],
  commonProjects_billingDashboard: [1, 2],
  commonProjects_disposition: [1, 2, 3, 7, 8, 9, 10, 11, 13],
  commonProjects_materialListApproval: [1, 2],
  commonProjects_offerRequest: [1, 2, 3, 8, 10, 11, 13],
  commonProjects_orders: [1, 2, 3, 7, 8, 9, 13],
  commonProjects_projects: [1, 2, 3, 7, 8, 9, 10, 11, 12, 13],
  commonProjects_reports: [1, 2, 3, 7, 8, 9, 10, 11, 12, 13],
  commonProjects_timeSheetsApproval: [1, 2],
  commonProjects_toDoTask: [1, 2],
  constructionBoard: [1, 2],
  constructionBoard_board: [1, 2],
  constructionBoard_offerRequest: [1, 2],
  customers: [1, 2, 3, 7, 8, 9, 10, 11, 13, 15],
  customers_complaints: [1, 2],
  dashboard: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16],
  devices: [1, 2, 3, 7, 8, 9, 10, 11, 12, 13, 15],
  devices_coolers: [1, 2],
  devices_dehumidifications: [1, 2, 3, 7, 8, 9, 10, 11, 12, 13, 15],
  devices_heatersAir: [1, 2, 3, 7, 8, 9, 10, 11, 12, 13, 15],
  devices_heatersWater: [1, 2, 3, 7, 8, 9, 10, 11, 12, 13, 15],
  devices_heatingCurves: [1, 2],
  devices_hybrids: [1, 2, 3, 7, 8, 9, 10, 11],
  devices_missingMaterials: [1, 2],
  devices_peripherals: [1, 2, 3, 7, 8, 9, 10, 11, 12, 13, 15],
  devices_sales: [1, 2, 3, 7, 8, 9, 10, 11],
  devices_silos: [1, 2, 3, 7, 8, 9, 10, 11, 12, 13, 15],
  devices_spareParts: [1, 2],
  devices_storages: [1, 2, 3, 15],
  devices_tools: [1, 2],
  devices_utilization: [1, 2, 3, 7, 8, 9, 10, 13, 15],
  heater: [1, 3, 5, 6, 12],
  inbox: [1, 2],
  marketPlace: [1, 2],
  myAccount: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14],
  pm: [1, 5, 6],
  pm_heaters: [1, 5, 6],
  pm_projects: [1, 5, 6],
  pm_users: [1, 5, 6],
  pm_users_all: [1, 5, 6],
  pm_users_create: [1, 5, 6],
  projects: [1, 2, 3, 7, 8, 9, 10, 11, 15, 16],
  projects_billingDashboard: [1, 2, 3, 7, 8, 9, 10, 11, 15],
  projects_kanbanBoard: [1, 2, 3, 7, 8, 9, 10, 11, 15, 16],
  projects_materialListApproval: [1, 2, 3, 7, 8, 9, 10, 11, 15],
  projects_offerRequest: [1, 2, 3, 7, 8, 9, 10, 11, 15, 16],
  projects_opportunities: [1, 2, 3, 7, 8, 9, 10, 11, 16],
  projects_orders: [1, 2, 3, 7, 8, 9, 10, 11, 15],
  projects_regions: [1, 2, 3, 7, 8, 9, 10, 11, 12, 13, 15],
  projects_timeSheetsApproval: [1, 2, 3, 7, 8, 9, 10, 11, 15],
  silo: [1, 3, 4, 12, 14],
  statistics: [1, 2, 3, 7, 8, 9, 10, 13],
  statistics_heaters: [1, 2],
  statistics_projects: [1, 2, 3, 7, 8, 9, 13],
  statistics_sales: [1, 2, 3, 8, 10, 13],
  statistics_silos: [1, 2, 3],
  statistics_suppliers: [1, 2, 3, 7, 8, 9, 13],
  supplier: [4, 14],
  supplier_orders: [4, 14],
  supplier_silos: [4, 14],
  supplier_users: [4],
  supplier_users_all: [4],
  supplier_users_create: [4],
};

export const ZERO_ID = '000000000000000000000000';

export interface Probe {
  name: string;
  method: 'GET' | 'POST' | 'PUT' | 'DELETE';
  path: string;
  body?: unknown;
  /** Role ids the API lets through. Everyone else must get 403. */
  allow?: number[];
  /** Only these role ids must get 403; the rest are not checked. For routes whose full allow list is not agreed yet. */
  deny?: number[];
  /** Sent to allowed roles too: the target does not exist, so nothing changes. Unsafe probes only go to denied roles. */
  safeWhenAllowed: boolean;
  /** Open staging bug: the denied role still gets through. Reported as an annotation, not a failure. */
  known?: string;
}

/** Customer and supplier logins: never manage tenant data. */
const OUTSIDERS = [4, 6, 14];
const MANAGERS = [1, 2, ...MENU.admin_users];
const ALL_ROLES = [1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17];

/** Routes with a role check in the API. Denied roles are stopped before anything is written. */
export const PROBES: Probe[] = [
  { name: 'create heater', method: 'POST', path: 'heater', body: {}, allow: [2, 7], safeWhenAllowed: false },
  { name: 'create cooler', method: 'POST', path: 'cooler', body: {}, allow: [2, 7], safeWhenAllowed: false },
  { name: 'create dehumidifier', method: 'POST', path: 'dehumidification', body: {}, allow: [2, 7], safeWhenAllowed: false },
  { name: 'create peripheral', method: 'POST', path: 'peripheral', body: {}, allow: [2, 7], safeWhenAllowed: false },
  { name: 'create silo', method: 'POST', path: 'silo', body: {}, allow: [2, 7], safeWhenAllowed: false },
  { name: 'delete heater', method: 'DELETE', path: `heater/${ZERO_ID}`, allow: [2, 7], safeWhenAllowed: true },
  { name: 'delete manufacturer', method: 'DELETE', path: `manufacturer/${ZERO_ID}`, allow: [2], safeWhenAllowed: true },
  { name: 'undo delivery note', method: 'DELETE', path: `materialList/${ZERO_ID}/log`, allow: [1, 2, 3, 7], safeWhenAllowed: true },
  { name: 'set 2FA roles', method: 'PUT', path: 'config/enforce-2fa-roles', body: {}, allow: [1], safeWhenAllowed: false },
  // User managers: super admin, admin, and roles with the admin_users menu.
  { name: 'create user', method: 'POST', path: 'user', body: {}, allow: MANAGERS, safeWhenAllowed: false },
  { name: 'edit other user', method: 'PUT', path: 'user', body: { _id: ZERO_ID }, allow: MANAGERS, safeWhenAllowed: true },

  // Routes with no role check in the API today (15 Dec 2026). The deny lists are the clear cases only.
  {
    name: 'list users of every tenant',
    method: 'GET',
    path: 'usersForSuperAdmin',
    deny: ALL_ROLES.filter((r) => r > 2),
    safeWhenAllowed: true,
    known: 'no role or company check: returns every user of every tenant with addresses',
  },
  {
    name: 'delete user',
    method: 'DELETE',
    path: `user/${ZERO_ID}`,
    deny: ALL_ROLES.filter((r) => !MANAGERS.includes(r)),
    safeWhenAllowed: true,
    known: 'no role check on user delete',
  },
  {
    name: 'delete project',
    method: 'DELETE',
    path: `project/${ZERO_ID}`,
    deny: OUTSIDERS,
    safeWhenAllowed: true,
    known: 'no role or company check on project delete',
  },
  {
    name: 'delete delivery note',
    method: 'DELETE',
    path: `materialList/${ZERO_ID}`,
    deny: OUTSIDERS,
    safeWhenAllowed: true,
    known: 'no role check on material list delete',
  },
  {
    name: 'billing dashboard',
    method: 'GET',
    path: 'billingDashboardByQuery',
    deny: OUTSIDERS,
    safeWhenAllowed: true,
    known: 'no role check: tenant-wide billing figures',
  },
  // Found 16 Dec 2026: the customer and supplier accounts read whole tenant lists.
  { name: 'list all customers', method: 'GET', path: 'customers?size=1', deny: OUTSIDERS, safeWhenAllowed: true, known: 'no role check: customer and supplier accounts get every customer of the tenant' },
  { name: 'list all projects', method: 'GET', path: 'projects?size=1', deny: OUTSIDERS, safeWhenAllowed: true, known: 'no role check: customer and supplier accounts get every project of the tenant' },
  { name: 'list all heaters', method: 'GET', path: 'heaters?size=1', deny: OUTSIDERS, safeWhenAllowed: true, known: 'no role check: customer and supplier accounts get every heater of the tenant' },
];
