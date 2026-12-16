import base from '../playwright.config';
import { defineConfig } from '@playwright/test';
import path from 'path';

// Browser load probe: npx playwright test -c tools/capacity-ui.config.ts --workers=N
export default defineConfig({
  ...base,
  testDir: '.',
  testMatch: 'capacity-ui.spec.ts',
  projects: undefined,
  globalSetup: path.join(__dirname, '..', 'global-setup.ts'),
  outputDir: path.join(__dirname, '..', 'test-results', 'capacity'),
  retries: 0,
  reporter: 'dot',
});
