import { DatabaseSync } from 'node:sqlite';
import { join } from 'node:path';
import { expect, test, type Page } from '@playwright/test';
import { BASE, Server } from './server';

// The app speaks German and English. Changing the language draws the texts again, but never
// starts a page over: whatever is open keeps what was typed.
const server = new Server();
test.beforeAll(async () => server.start());
test.afterAll(async () => server.close());

const language = (page: Page) => page.evaluate(() => document.documentElement.lang);

/** The switch is in the settings; other tabs follow at once. */
async function choose(page: Page, name: 'Deutsch' | 'English') {
	const settings = await page.context().newPage();
	await settings.goto('/settings');
	await settings.getByRole('radio', { name }).click();
	await expect(settings.getByRole('radio', { name })).toBeChecked();
	await settings.close();
}

/** Puts a mark on an element that a page built again would not have. */
const mark = (page: Page, selector: string) =>
	page.locator(selector).first().evaluate((node) => void ((node as unknown as { kept: boolean }).kept = true));
const kept = (page: Page, selector: string) =>
	page.locator(selector).first().evaluate((node) => (node as unknown as { kept?: boolean }).kept === true);

test.describe('without a choice', () => {
	test.use({ locale: 'en-US' });

	test('a new installation follows the browser and keeps the choice', async ({ page }) => {
		await page.goto('/');
		await expect(page.getByRole('heading', { name: 'Tools' })).toBeVisible();
		expect(await language(page)).toBe('en');
		await page.goto('/settings');
		await page.getByRole('radio', { name: 'Deutsch' }).click();
		await expect(page.getByRole('heading', { name: 'Allgemein' })).toBeVisible();
		await expect(page).toHaveTitle('Einstellungen – netdeck');
		expect(await language(page)).toBe('de-CH');
		await page.reload();
		await expect(page.getByRole('heading', { name: 'Allgemein' })).toBeVisible();
	});

	test('an installation from before stays German, also with a stored layout', async ({ page }) => {
		await server.stop();
		const db = new DatabaseSync(join(server.dataDir, 'netdeck.db'));
		const { changes } = db.prepare("DELETE FROM settings WHERE key = 'ui.default_language'").run();
		db.close();
		expect(changes).toBe(1);
		await server.start();
		await page.goto('/');
		await expect(page.getByRole('heading', { name: 'Werkzeuge' })).toBeVisible();
		await page.evaluate(() => localStorage.setItem('netdeck.ui', JSON.stringify({ sidebarWidth: 300 })));
		await page.reload();
		await expect(page.getByRole('heading', { name: 'Werkzeuge' })).toBeVisible();
		expect(await language(page)).toBe('de-CH');
	});
});

test('an open note keeps its text, cursor and undo steps', async ({ page }) => {
	await page.goto('/m/desk/note/new');
	await page.getByLabel('Titel').fill('Umbau');
	const text = page.locator('.cm-content');
	await text.click();
	await page.keyboard.type('Erste Zeile');
	await page.keyboard.press('ArrowLeft');
	await mark(page, '.cm-content');
	await choose(page, 'English');
	await expect(page.getByLabel('Title')).toHaveValue('Umbau');
	await expect(page.getByRole('status').filter({ hasText: 'Saved' })).toBeVisible();
	expect(await kept(page, '.cm-content')).toBe(true);
	await text.focus();
	await page.keyboard.type('X');
	await expect(text).toContainText('Erste ZeilXe');
	await page.keyboard.press('Control+z');
	await expect(text).toContainText('Erste Zeile');
	await choose(page, 'Deutsch');
	await expect(page.getByLabel('Titel')).toHaveValue('Umbau');
});

test('an open sketch keeps its drawing and its tool', async ({ page }) => {
	await page.goto('/m/sketch/new');
	const canvas = page.locator('canvas.interactive');
	await expect(canvas).toBeVisible();
	await page.keyboard.press('r');
	const box = (await canvas.boundingBox())!;
	await page.mouse.move(box.x + 400, box.y + 250);
	await page.mouse.down();
	await page.mouse.move(box.x + 560, box.y + 340, { steps: 5 });
	await page.mouse.up();
	await expect(page.getByRole('status').filter({ hasText: 'Gespeichert' })).toBeVisible();
	const id = page.url().split('/').pop();
	const revision = async () =>
		((await (await page.request.get(`${BASE}/api/m/sketch/entries/${id}`)).json()) as { revision: number }).revision;
	const before = await revision();
	await mark(page, 'canvas.interactive');
	await expect(page.locator('.excalidraw').getByText('Strich', { exact: true })).toBeVisible();
	await choose(page, 'English');
	const editor = page.locator('.excalidraw');
	await expect(editor.getByText('Stroke', { exact: true })).toBeVisible();
	await expect(editor.getByText('Strich', { exact: true })).toHaveCount(0);
	await expect(page.getByRole('status').filter({ hasText: 'Saved' })).toBeVisible();
	expect(await kept(page, 'canvas.interactive')).toBe(true);
	// Texts the German translation lacks follow as well.
	await page.locator('.main-menu-trigger').click();
	await expect(editor.getByText('Find on canvas')).toBeVisible();
	await choose(page, 'Deutsch');
	await expect(editor.getByText('Find on canvas')).toHaveCount(0);
	await expect(editor.getByText('Strich', { exact: true })).toBeVisible();
	expect(await revision()).toBe(before);
});

test('an import and an open dialog keep what was entered', async ({ page }) => {
	await page.goto('/m/ping/new');
	const targets = page.locator('textarea');
	await targets.fill('192.0.2.1 Core-A\n192.0.2.300 Drucker');
	await expect(page.getByText('Ungültig: keine gültige IP-Adresse 192.0.2.300')).toBeVisible();
	await mark(page, 'textarea');
	await choose(page, 'English');
	await expect(page.getByText('Invalid: not a valid IP address 192.0.2.300')).toBeVisible();
	await expect(targets).toHaveValue('192.0.2.1 Core-A\n192.0.2.300 Drucker');
	expect(await kept(page, 'textarea')).toBe(true);

	await page.goto('/m/mac?plan=new');
	const dialog = page.getByRole('dialog', { name: 'New migration' });
	await dialog.getByLabel('Project name').fill('Umbau Halle 2');
	await dialog.getByLabel('Customer').fill('Beispiel AG');
	await choose(page, 'Deutsch');
	const german = page.getByRole('dialog', { name: 'Neue Migration' });
	await expect(german.getByLabel('Projektname')).toHaveValue('Umbau Halle 2');
	await expect(german.getByLabel('Kunde')).toHaveValue('Beispiel AG');
});

test('an assessment keeps an answer that is being typed', async ({ page }) => {
	await page.goto('/m/survey?project=new');
	await page.getByLabel('Kunde', { exact: true }).fill('Beispiel AG');
	await page.getByLabel('Projektname').fill('Netz');
	await page.getByRole('button', { name: 'Aufnahme erstellen' }).click();
	const answer = page.locator('textarea').first();
	await answer.fill('Die Switches sind alt.');
	await mark(page, 'textarea');
	await choose(page, 'English');
	await expect(page.getByRole('button', { name: 'Completion & reports' })).toBeVisible();
	await expect(answer).toHaveValue('Die Switches sind alt.');
	expect(await kept(page, 'textarea')).toBe(true);
	// The questions and the customer report stay German.
	await expect(page.getByText('Was hat den Anstoss für dieses Projekt gegeben?')).toBeVisible();
	await page.getByRole('button', { name: 'Completion & reports' }).click();
	await page.getByRole('button', { name: 'Reports', exact: true }).click();
	const paper = page.locator('.survey-paper');
	await expect(paper.getByRole('heading', { name: 'Bestandesaufnahme' })).toBeVisible();
	await expect(paper).toContainText('Die Switches sind alt.');
	await choose(page, 'Deutsch');
});

test('customer reports of the MAC comparison stay German', async ({ page }) => {
	await choose(page, 'English');
	await page.goto('/m/mac');
	await page.getByLabel('MAC table Before').fill('10 0011.2233.4401 dynamic Gi1\n10 0011.2233.4402 dynamic Gi2');
	await page.getByLabel('MAC table After').fill('10 0011.2233.4401 dynamic Gi1');
	await page.getByRole('button', { name: 'Compare', exact: true }).click();
	await expect(page.getByRole('button', { name: 'Missing · 1' })).toBeVisible();
	await expect(page.locator('tbody')).toContainText('Before/Gi1');
	await page.evaluate(() => { window.print = () => {}; });
	await page.getByText('Print PDF').click();
	const paper = page.locator('.mac-print');
	await expect(paper).toHaveCount(1);
	const text = (await paper.textContent()) ?? '';
	expect(text).toContain('MAC-Abgleich');
	expect(text).toContain('Fehlend');
	expect(text).toContain('Vorher/Gi1');
	expect(text).not.toMatch(/Before|After|Missing/);
	await choose(page, 'Deutsch');
});

test('the page for a stopped netdeck follows the language', async ({ page }) => {
	await page.goto('/settings');
	await page.getByRole('radio', { name: 'English' }).click();
	await page.goto('/offline.html');
	await expect(page.getByRole('heading', { name: 'netdeck is not running' })).toBeVisible();
	await expect(page.getByText(/Next attempt in \d s/)).toBeVisible();
});

test('the bandwidth calculator keeps its tab and the number typed last', async ({ page }) => {
	await page.goto('/settings');
	await page.getByRole('radio', { name: 'Deutsch' }).click();
	await page.goto('/embed/bandwidth');
	const app = page.frameLocator('iframe');
	const count = app.locator('#wired-mix [name="count"]').first();
	await count.fill('37');
	await app.getByRole('tab', { name: 'WLAN' }).click();
	const wireless = app.locator('#wlan-mix [name="count"]').first();
	await wireless.click();
	await page.keyboard.press('Control+a');
	await page.keyboard.type('48'); // still in the field, never left
	await choose(page, 'English');
	await expect(app.getByRole('button', { name: 'Reset' })).toBeVisible();
	await expect(app.getByRole('tab', { name: 'WLAN' })).toHaveAttribute('aria-selected', 'true');
	await expect(wireless).toHaveValue('48');
	await expect(count).toHaveValue('37');
	await expect(app.getByText('Recommended APs').first()).toBeVisible();
	await choose(page, 'Deutsch');
	await expect(app.getByRole('button', { name: 'Zurücksetzen' })).toBeVisible();
	await expect(wireless).toHaveValue('48');
});
