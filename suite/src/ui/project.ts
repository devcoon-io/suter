import { Locator, Page, expect } from '@playwright/test';

/** Same format as the app's date inputs (DD.MM.YYYY). */
export const dmy = (d: Date) =>
  `${String(d.getDate()).padStart(2, '0')}.${String(d.getMonth() + 1).padStart(2, '0')}.${d.getFullYear()}`;

/** Project page, opened by id. Waits until the header shows the project's name. */
export class ProjectPage {
  constructor(readonly page: Page, readonly id: string) {}

  /** Reload the page (openAs already put the token in and opened it once). */
  async open(name: string) {
    if (!this.page.url().includes(this.id)) await this.page.goto(`/projects/kanbanBoard/${this.id}`);
    await expect(this.page.getByText(name, { exact: true }).first()).toBeVisible();
    return this;
  }

  /** Header chip with the project's state label. */
  stateChip = () => this.page.locator('.state-chip');

  tab = (name: string) => this.page.getByRole('navigation').getByText(name, { exact: true });

  /** State buttons next to the schedule (back state, next state). Not the ones inside a dialog. */
  stateButton = (label: string) =>
    this.page.locator('app-project-overview').getByRole('button', { name: label, exact: true });

  /** Icon-only button (mat-icon text, e.g. 'add', 'delete'); these have no accessible name. */
  iconButton = (scope: Locator, icon: string) =>
    scope.getByRole('button').filter({ has: this.page.locator('mat-icon', { hasText: new RegExp(`^\\s*${icon}\\s*$`) }) });

  dialog = (title: string) => this.page.getByRole('dialog').filter({ has: this.page.getByRole('heading', { name: title }) });

  /** Click a request-making button and wait for the API answer to that path. */
  async clickAndWait(button: Locator, path: string | RegExp, method = 'POST') {
    const res = this.page.waitForResponse((r) => r.request().method() === method && (typeof path === 'string' ? r.url().includes(path) : path.test(r.url())));
    await button.click();
    const r = await res;
    expect(r.status(), `${method} ${r.url()}`).toBeLessThan(400);
    return r;
  }
}
