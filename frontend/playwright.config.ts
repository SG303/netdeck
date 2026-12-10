import { defineConfig } from '@playwright/test';

import { BASE } from './e2e/server';

// End-to-end tests against a real netdeck server in development mode with a
// temporary data directory (see e2e/server.ts). Build the UI first.

export default defineConfig({
	testDir: 'e2e',
	testMatch: '**/*.spec.ts',
	timeout: 60_000,
	workers: 1,
	use: { baseURL: BASE, trace: 'retain-on-failure' },
	projects: [{ name: 'chromium', use: { browserName: 'chromium' } }]
});
