import { expect } from '@playwright/test';
import { Api } from '../api';
import { Project } from './projects';

const H = 3_600_000;

/** Only active employees with an Abacus id for the tenant can be booked. */
export async function bookableEmployee(api: Api): Promise<{ _id: string; realName: string }> {
  const staff = await api.must<any[]>('GET', 'employeeUsersAvailableCompany');
  const employee = staff.find((u) => u.active && u.abacusId && !u.realName.includes('@'));
  expect(employee, 'an active employee with an Abacus id').toBeTruthy();
  return employee;
}

/** An open (unapproved) 07:00-18:00 work record for today, as the add dialog saves it. */
export async function createTimeSheet(api: Api, p: Project, employeeId: string): Promise<any> {
  const [priceList] = await api.must<any[]>('GET', 'priceListsTimeSheetWork');
  return api.must('POST', 'timeSheet', {
    project: p._id,
    date: new Date().toISOString(),
    employees: [employeeId],
    fromTime: 7 * H,
    toTime: 18 * H,
    workTime: 11 * H,
    workTotalTime: 11 * H,
    travelTime: 0,
    travelTotalTime: 0,
    billableAction: 1,
    travelBillableAction: 99,
    kmBillableAction: 99,
    priceList: priceList?._id,
    discount: 0,
    devices: [],
    spareParts: [],
    files: [],
    bandPrices: [],
  });
}

/** Approved records need a reason to be deleted. */
export const deleteTimeSheet = (api: Api, id: string) => api.must('DELETE', `timeSheet/${id}`, { reason: 'QA cleanup' });
