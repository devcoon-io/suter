import { defineConfig, devices } from '@playwright/test';
import { BASE_URL } from './src/env';

const workers = Number(process.env.WORKERS ?? 6);

export default defineConfig({
  globalSetup: './global-setup.ts',
  testDir: './tests',
  outputDir: './test-results',
  fullyParallel: true,
  workers,
  retries: 1,
  timeout: 90_000,
  expect: { timeout: 15_000 },
  reporter: [
    ['list'],
    ['html', { outputFolder: 'reports/html', open: 'never' }],
    ['json', { outputFile: 'reports/results.json' }],
    ['./tools/steps-reporter.mjs'],
  ],
  use: {
    baseURL: BASE_URL,
    locale: 'en-GB',
    timezoneId: 'Europe/Zurich',
    viewport: { width: 1600, height: 1000 },
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'off',
    actionTimeout: 15_000,
    navigationTimeout: 45_000,
  },
  projects: [
    { name: 'health', testDir: './tests/health' },
    { name: 'api', testDir: './tests/api' },
    { name: 'ui', testDir: './tests/ui', use: { ...devices['Desktop Chrome'], viewport: { width: 1600, height: 1000 }, screenshot: 'on' } },
  ],
});
