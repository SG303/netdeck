// Shared helpers for the Desk end-to-end tests: every test fails on a CSP
// violation, a non-local request or a blob: URL.
import { expect, test as base, type Page } from '@playwright/test';
import { BASE } from './server';

export const API = `${BASE}/api/m/desk`;
export const HEADERS = { Origin: BASE };

export interface Entry {
	id: string;
	revision: number;
	modified: string;
	body: string;
	title: string;
	in_project: string | null;
	[key: string]: unknown;
}

export interface Guard {
	requests: string[];
	saves: string[];
}

export const test = base.extend<{ guard: Guard }>({
	guard: [
		async ({ context, page }, use) => {
			const problems: string[] = [];
			const guard: Guard = { requests: [], saves: [] };
			context.on('request', (request) => {
				const url = new URL(request.url());
				guard.requests.push(request.url());
				if (url.protocol !== 'data:' && url.hostname !== 'localhost') {
					problems.push(`request to ${request.url()}`);
				}
				if (['PUT', 'POST'].includes(request.method()) && url.pathname.startsWith('/api/m/desk/entries')) {
					guard.saves.push((request.postDataJSON() as { body: string }).body);
				}
			});
			page.on('console', (msg) => {
				if (msg.text().includes('Content Security Policy')) problems.push(msg.text());
			});
			page.on('pageerror', (error) => problems.push(`page error: ${error.message}`));
			await context.addInitScript(() => {
				document.addEventListener('securitypolicyviolation', (e) => {
					console.error(`Content Security Policy violation: ${e.violatedDirective} ${e.blockedURI}`);
				});
				URL.createObjectURL = () => {
					console.error('Content Security Policy: blob: URL created');
					return '';
				};
			});
			await use(guard);
			expect(problems).toEqual([]);
		},
		{ auto: true }
	]
});

// Tall enough for the whole sample: the editor only renders visible lines.
export const content = (page: Page) => page.getByRole('textbox', { name: 'Notiz' });
export const line = (page: Page, text: string) => page.locator('.cm-line', { hasText: text });
export const saved = (page: Page) => expect(page.locator('.state')).toHaveText('Gespeichert');
export const mode = (page: Page) => page.locator('.cm-vim-panel');

export async function create(page: Page, fields: Record<string, unknown>): Promise<Entry> {
	const response = await page.request.post(`${API}/entries`, { data: fields, headers: HEADERS });
	expect(response.ok()).toBe(true);
	return (await response.json()) as Entry;
}

export async function load(page: Page, id: string): Promise<Entry> {
	return (await (await page.request.get(`${API}/entries/${id}`)).json()) as Entry;
}

export async function stored(page: Page, id: string): Promise<string> {
	return (await load(page, id)).body;
}

export async function setVim(page: Page, vim: boolean): Promise<void> {
	const response = await page.request.put(`${API}/settings`, {
		data: { types: ['CHA', 'SR'], vim },
		headers: HEADERS
	});
	expect(response.ok()).toBe(true);
}

export async function open(page: Page, body: string, fields: Record<string, unknown> = {}): Promise<Entry> {
	const entry = await create(page, { title: 'Testnotiz', body, ...fields });
	await page.goto(`/m/desk/note/${entry.id}`);
	await expect(content(page)).toBeVisible();
	return entry;
}

export async function toEnd(page: Page): Promise<void> {
	await content(page).focus();
	await page.keyboard.press('Control+End');
}
