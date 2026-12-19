// Desk notes (issue #25, stage 1) in the built UI against a real server.
import { expect, test as base, type Page } from '@playwright/test';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { BASE, Server } from './server';

const server = new Server();
const API = `${BASE}/api/m/desk`;
const SAMPLE = readFileSync(resolve(import.meta.dirname, 'desk-sample.md'), 'utf-8').replaceAll('\r\n', '\n');
const PNG = Buffer.from(
	'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==',
	'base64'
);
const PNG_PATH = `images/${createHash('sha256').update(PNG).digest('hex')}.png`;
const HEADERS = { Origin: BASE };

interface Entry {
	id: string;
	revision: number;
	modified: string;
	body: string;
	title: string;
	in_project: string | null;
	[key: string]: unknown;
}

interface Guard {
	requests: string[];
	saves: string[];
}

// Every test fails on a CSP violation, a non-local request or a blob: URL.
const test = base.extend<{ guard: Guard }>({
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
test.use({ viewport: { width: 1280, height: 1600 } });
test.beforeAll(async () => server.start());
test.afterAll(async () => server.stop());

const content = (page: Page) => page.getByRole('textbox', { name: 'Notiz' });
const line = (page: Page, text: string) => page.locator('.cm-line', { hasText: text });
const saved = (page: Page) => expect(page.locator('.state')).toHaveText('Gespeichert');
const mode = (page: Page) => page.locator('.cm-vim-panel');

async function create(page: Page, fields: Record<string, unknown>): Promise<Entry> {
	const response = await page.request.post(`${API}/entries`, { data: fields, headers: HEADERS });
	expect(response.ok()).toBe(true);
	return (await response.json()) as Entry;
}

async function load(page: Page, id: string): Promise<Entry> {
	return (await (await page.request.get(`${API}/entries/${id}`)).json()) as Entry;
}

async function stored(page: Page, id: string): Promise<string> {
	return (await load(page, id)).body;
}

async function setVim(page: Page, vim: boolean): Promise<void> {
	const response = await page.request.put(`${API}/settings`, {
		data: { types: ['CHA', 'SR'], vim },
		headers: HEADERS
	});
	expect(response.ok()).toBe(true);
}

async function open(page: Page, body: string, fields: Record<string, unknown> = {}): Promise<Entry> {
	const entry = await create(page, { title: 'Testnotiz', body, ...fields });
	await page.goto(`/m/desk/note/${entry.id}`);
	await expect(content(page)).toBeVisible();
	return entry;
}

async function toEnd(page: Page): Promise<void> {
	await content(page).focus();
	await page.keyboard.press('Control+End');
}

async function sendImage(page: Page, type: 'paste' | 'drop', bytes: Buffer, mime = 'image/png', text = '') {
	await content(page).evaluate(
		(el, { type, base64, mime, text }) => {
			const data = new DataTransfer();
			const raw = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
			data.items.add(new File([raw], 'bild', { type: mime }));
			if (text) data.setData('text/plain', text);
			const box = el.getBoundingClientRect();
			const init = { bubbles: true, cancelable: true };
			el.dispatchEvent(
				type === 'paste'
					? new ClipboardEvent('paste', { ...init, clipboardData: data })
					: new DragEvent('drop', {
							...init,
							dataTransfer: data,
							clientX: box.left + 60,
							clientY: box.top + 35
						})
			);
		},
		{ type, base64: bytes.toString('base64'), mime, text }
	);
}

test('a new note is stored on its first edit, found and kept after a reload', async ({ page, guard }) => {
	await page.goto('/m/desk');
	await expect(page.getByText('Noch keine Notizen')).toBeVisible();
	await page.getByRole('link', { name: 'Neue Notiz' }).first().click();
	await expect(page).toHaveURL(/\/m\/desk\/note\/new$/);
	await expect(page.getByRole('textbox', { name: 'Titel' })).toBeFocused();
	await page.waitForTimeout(1500);
	expect(guard.saves).toEqual([]);

	await page.keyboard.type('Uplink Lager');
	await page.keyboard.press('Enter');
	await expect(content(page)).toBeFocused();
	await page.keyboard.type('Gateway 192.0.2.10 an Gi1/0/1, Übergabe am Freitag.');
	await saved(page);
	await expect(page).toHaveURL(/\/m\/desk\/note\/[0-9a-f-]{36}$/);
	const id = page.url().split('/').at(-1)!;
	const entry = await load(page, id);
	expect(entry.title).toBe('Uplink Lager');
	expect(entry.body).toBe('Gateway 192.0.2.10 an Gi1/0/1, Übergabe am Freitag.');

	await page.reload();
	await expect(line(page, 'Gateway')).toHaveText('Gateway 192.0.2.10 an Gi1/0/1, Übergabe am Freitag.');
	await expect(page.getByRole('textbox', { name: 'Titel' })).toHaveValue('Uplink Lager');

	await page.getByRole('link', { name: 'Notizen' }).click();
	const search = page.getByRole('textbox', { name: 'Notizen durchsuchen' });
	for (const term of ['0.2.1', 'gi1/0/1', 'übergabe']) {
		await search.fill(term);
		await expect(page.getByRole('row').filter({ hasText: 'Uplink Lager' })).toBeVisible();
	}
	await search.fill('Gi');
	await expect(page.getByText('Mindestens 3 Zeichen')).toBeVisible();
	await search.fill('0.2.1');
	await page.getByRole('row').filter({ hasText: 'Uplink Lager' }).click();
	await expect(page).toHaveURL(new RegExp(`/m/desk/note/${id}$`));
	expect((await load(page, id)).modified).toBe(entry.modified);
});

test('live preview hides markup except on the cursor line', async ({ page }) => {
	await open(page, SAMPLE);
	const heading = page.locator('.cm-h1');
	await expect(heading).toHaveText('Switch-Migration Beispiel AG');
	await expect(line(page, 'Termin mit')).toHaveText(
		'Termin mit Beispiel AG am Donnerstag. Der Hostname sw_core_01 bleibt, sw_access_12 wird ersetzt. VLAN 30 entfällt.'
	);
	await expect(page.locator('.cm-strong', { hasText: 'Beispiel AG' })).toHaveCSS('font-weight', '650');
	await expect(page.locator('.cm-inline-code')).toHaveText('sw_access_12');

	await heading.click();
	await expect(heading).toHaveText('# Switch-Migration Beispiel AG');
	await expect(line(page, 'Termin mit')).not.toContainText('**');
	await page.keyboard.press('ArrowDown');
	await page.keyboard.press('ArrowDown');
	await expect(heading).toHaveText('Switch-Migration Beispiel AG');
	await expect(line(page, 'Termin mit')).toContainText('**Beispiel AG** am *Donnerstag*');

	await expect(line(page, 'Rack A zuerst')).toHaveText('•Rack A zuerst');
	await expect(line(page, 'Abnahme')).toHaveText('10.Abnahme');
	const code = line(page, 'kein Fett');
	await expect(code).toHaveText(' description ** kein Fett ** sw_core_01');
	expect(await code.evaluate((el) => getComputedStyle(el).fontFamily)).toContain('monospace');
	await expect(line(page, 'keine Aufgabe').getByRole('checkbox')).toHaveCount(0);
	await expect(line(page, '192.0.2.10')).toHaveText('| sw_core   | 192.0.2.10   | **aktiv** |');
});

test('checkboxes work on every line; links and foreign content are safe', async ({ page, guard }) => {
	const entry = await open(page, SAMPLE);
	const item = line(page, 'Firmware prüfen');
	await item.getByRole('checkbox').click();
	await expect(item.getByRole('checkbox')).toBeChecked();
	await saved(page);
	const checked = SAMPLE.replace('  - [ ] Firmware', '  - [x] Firmware');
	await expect.poll(() => stored(page, entry.id)).toBe(checked);

	// On the cursor line the box stays a box, as in Obsidian.
	await item.click({ position: { x: 200, y: 8 } });
	await expect(item).toContainText('- ');
	await item.getByRole('checkbox').click();
	await expect(item.getByRole('checkbox')).not.toBeChecked();
	await expect.poll(() => stored(page, entry.id)).toBe(SAMPLE);

	const editor = content(page);
	await line(page, 'Fremdes Bild').scrollIntoViewIfNeeded();
	await expect(line(page, 'Fremdes Bild')).toHaveText('![Fremdes Bild](https://example.com/extern.png)');
	await expect(line(page, 'javascript:')).toHaveText('[Skript](javascript:alert(1))');
	await expect(line(page, 'onerror')).toHaveText('<img src="https://example.com/html.png" onerror="alert(1)">');
	await expect(editor.locator('img[src], script, iframe')).toHaveCount(0);

	const links = editor.locator('.cm-link');
	await expect(links).toHaveText(['Herstellerdoku', 'Task Lieferfrist', 'https://example.com/direkt']);
	await links.nth(1).click();
	await expect(page).toHaveURL(/\/m\/desk\/note\/3f0c2a44-5a0e-4d0c-9d5e-0a1b2c3d4e5f$/);
	await expect(page.getByRole('heading', { name: 'Notiz nicht gefunden' })).toBeVisible();
	expect(guard.requests.filter((url) => new URL(url).hostname.endsWith('example.com'))).toEqual([]);
});

test('opening and closing never writes; an edit changes only its character', async ({ page, guard }) => {
	const entry = await open(page, SAMPLE.replaceAll('\n', '\r\n'));
	expect(entry.body).toBe(SAMPLE);
	guard.saves.length = 0;

	await content(page).focus();
	await page.keyboard.press('Control+End');
	await page.keyboard.press('Control+Home');
	for (let i = 0; i < 40; i++) await page.keyboard.press('ArrowDown');
	await page.getByRole('button', { name: 'Details ein- oder ausblenden' }).click();
	await page.getByRole('button', { name: 'Details ein- oder ausblenden' }).click();
	await page.waitForTimeout(1500); // longer than the autosave delay
	await page.getByRole('link', { name: 'Start', exact: true }).click();
	await expect(page).toHaveURL(/\/$/);
	expect(guard.saves).toEqual([]);
	const after = await load(page, entry.id);
	expect([after.body, after.revision, after.modified]).toEqual([SAMPLE, entry.revision, entry.modified]);

	await page.goto(`/m/desk/note/${entry.id}`);
	await line(page, 'Termin mit').click();
	await page.keyboard.press('End');
	await page.keyboard.type('!');
	await saved(page);
	const at = SAMPLE.indexOf('entfällt.~~') + 'entfällt.~~'.length;
	const expected = `${SAMPLE.slice(0, at)}!${SAMPLE.slice(at)}`;
	expect(guard.saves).toEqual([expected]);
	expect(Buffer.from(await stored(page, entry.id))).toEqual(Buffer.from(expected));
	await page.keyboard.press('Control+z');
	await expect.poll(() => stored(page, entry.id)).toBe(SAMPLE);
});

test('fields, customer suggestions, project membership and delete', async ({ page }) => {
	const project = await create(page, {
		title: 'Core-Wechsel Nord',
		customer: 'Beispiel AG',
		ticket: 'CHA-1234',
		project: true
	});
	await page.goto('/m/desk/note/new');
	await expect(page.getByRole('textbox', { name: 'Titel' })).toBeFocused();
	await page.keyboard.type('Call Betrieb');
	const panel = page.getByRole('complementary', { name: 'Eigenschaften' });
	await panel.getByLabel('Typ').selectOption('SR');
	await panel.getByLabel('Projekt', { exact: true }).selectOption({ label: 'Core-Wechsel Nord' });
	// The project fills customer and ticket while they are empty.
	await expect(panel.getByLabel('Kunde')).toHaveValue('Beispiel AG');
	await expect(panel.getByLabel('Ticket')).toHaveValue('CHA-1234');
	await panel.getByLabel('Person').fill('Team Nord');
	await saved(page);
	const id = page.url().split('/').at(-1)!;
	const member = await load(page, id);
	expect([member.type, member.customer, member.person, member.in_project]).toEqual([
		'SR',
		'Beispiel AG',
		'Team Nord',
		project.id
	]);
	await expect(page.locator('#desk-customers option[value="Beispiel AG"]')).toHaveCount(1);

	// The project lists its member; a project has no project of its own.
	await panel.getByRole('link', { name: 'Projekt öffnen' }).click();
	await expect(page).toHaveURL(new RegExp(`/m/desk/note/${project.id}$`));
	await expect(panel.getByRole('link', { name: /Call Betrieb/ })).toBeVisible();
	await expect(panel.getByLabel('Projekt', { exact: true })).toHaveCount(0);

	await page.getByRole('button', { name: 'Weitere Aktionen' }).click();
	await page.getByRole('menuitem', { name: 'Löschen' }).click();
	const dialog = page.getByRole('dialog', { name: 'Notiz löschen?' });
	await dialog.getByRole('button', { name: 'Löschen' }).click();
	await expect(page).toHaveURL(/\/m\/desk$/);
	expect((await page.request.get(`${API}/entries/${project.id}`)).status()).toBe(404);
	expect((await load(page, id)).in_project).toBeNull();
	await expect(page.getByRole('row').filter({ hasText: 'Call Betrieb' })).toBeVisible();
});

test('conflicts keep the local text; clean editors follow other tabs', async ({ page, context }) => {
	const entry = await open(page, 'Erste Zeile');
	const other = await context.newPage();
	await other.goto(`/m/desk/note/${entry.id}`);
	await expect(content(other)).toBeVisible();

	// A change in tab B reloads the clean editor in tab A.
	await line(other, 'Erste Zeile').click();
	await other.keyboard.press('End');
	await other.keyboard.type(' von B');
	await saved(other);
	await expect(line(page, 'Erste Zeile')).toHaveText('Erste Zeile von B');
	await expect(page.getByRole('alert')).toHaveCount(0);

	// Typing for a while saves several times without ever seeing its own changes as a conflict.
	for (let i = 0; i < 6; i++) {
		await other.keyboard.type(` ${i}`);
		await other.waitForTimeout(700);
	}
	await saved(other);
	await expect(other.getByRole('alert')).toHaveCount(0);
	await expect(line(page, 'Erste Zeile')).toHaveText('Erste Zeile von B 0 1 2 3 4 5');

	// Unsaved edits in tab A meet a save elsewhere: banner, local text kept.
	const current = await load(page, entry.id);
	await line(page, 'Erste Zeile').click();
	await page.keyboard.press('End');
	await page.keyboard.type(' A');
	const response = await page.request.put(`${API}/entries/${entry.id}`, {
		data: { title: current.title, status: 'active', body: 'Fremd', revision: current.revision, client: 'test' },
		headers: HEADERS
	});
	expect(response.ok()).toBe(true);
	const banner = page.getByRole('alert');
	await expect(banner).toContainText('Diese Notiz wurde anderswo geändert.');
	await expect(line(page, 'Erste Zeile')).toHaveText('Erste Zeile von B 0 1 2 3 4 5 A');
	await expect(line(other, 'Fremd')).toBeVisible();
	await banner.getByRole('button', { name: 'Meine Version behalten' }).click();
	await saved(page);
	expect(await stored(page, entry.id)).toBe('Erste Zeile von B 0 1 2 3 4 5 A');

	// A deletion elsewhere offers to save the text as a new note.
	const latest = await load(page, entry.id);
	await other.close();
	await page.request.delete(`${API}/entries/${entry.id}?revision=${latest.revision}&client=test`, {
		data: {},
		headers: HEADERS
	});
	await expect(banner).toContainText('Diese Notiz wurde anderswo gelöscht.');
	await banner.getByRole('button', { name: 'Als neue Notiz speichern' }).click();
	await saved(page);
	await expect(page).not.toHaveURL(new RegExp(entry.id));
	const copy = page.url().split('/').at(-1)!;
	expect(await stored(page, copy)).toBe('Erste Zeile von B 0 1 2 3 4 5 A');
});

test('images are pasted and dropped, stored unchanged and rendered', async ({ page, guard }) => {
	const entry = await open(page, 'Vorher\n\nNachher\n');
	await line(page, 'Vorher').click();
	await page.keyboard.press('End');
	await sendImage(page, 'paste', PNG);
	const picture = content(page).getByRole('img', { name: 'Bild' });
	await expect(picture).toHaveAttribute('src', `/api/m/desk/${PNG_PATH}`);
	await expect.poll(() => picture.evaluate((el: HTMLImageElement) => el.naturalWidth)).toBe(1);
	await page.keyboard.type(' danach');
	await saved(page);
	expect(await stored(page, entry.id)).toBe(`Vorher![](${PNG_PATH}) danach\n\nNachher\n`);
	expect(await (await page.request.get(`${API}/${PNG_PATH}`)).body()).toEqual(PNG);

	await page.keyboard.press('Control+End');
	await expect(line(page, 'Vorher')).toHaveText('Vorher danach');
	await page.reload();
	await expect(picture).toBeVisible();

	const second = await open(page, 'Erste Zeile\n');
	await sendImage(page, 'drop', PNG);
	await expect(picture).toBeVisible();
	await saved(page);
	await expect.poll(() => stored(page, second.id)).toContain(`![](${PNG_PATH})`);

	const before = await stored(page, second.id);
	await sendImage(page, 'paste', Buffer.from('kein Bild'));
	await expect(page.getByRole('status').filter({ hasText: 'Kein lesbares Bild' })).toBeVisible();
	await sendImage(page, 'drop', Buffer.from('%PDF-1.7'), 'application/pdf');
	await expect(page.getByRole('status').filter({ hasText: 'Nur PNG, JPEG, WebP oder GIF' })).toBeVisible();
	await expect(page.locator('.cm-pending')).toHaveCount(0);
	expect(await stored(page, second.id)).toBe(before);

	// Excel copies text plus a picture of it: the text is pasted.
	await toEnd(page);
	await sendImage(page, 'paste', PNG, 'image/png', 'Gi1/0/1\tsw_core');
	await saved(page);
	await expect.poll(() => stored(page, second.id)).toBe(`${before}Gi1/0/1\tsw_core`);
	expect(guard.requests.filter((url) => url.startsWith('blob:'))).toEqual([]);
});

test('Vim mode comes from the settings; jj and [[ links work in insert mode', async ({ page }) => {
	const target = await create(page, { title: 'Core-Wechsel Nord', customer: 'Beispiel AG' });
	await page.goto('/settings');
	const vim = page.getByRole('switch', { name: 'Vim-Modus im Editor' });
	await vim.click();
	await expect(vim).toHaveAttribute('aria-checked', 'true');
	try {
		const entry = await open(page, '');
		await expect(page.getByRole('switch', { name: /Vim/ })).toHaveCount(0); // none in the editor
		await content(page).focus();
		await page.keyboard.type('iProjekt');
		await page.keyboard.type('jj');
		await expect(mode(page)).toContainText('NORMAL');
		await saved(page);
		expect(await stored(page, entry.id)).toBe('Projekt');

		await page.keyboard.type('A siehe [[core');
		const list = page.getByRole('listbox');
		await expect(list.getByRole('option').first()).toContainText('Core-Wechsel Nord');
		await expect(list.getByRole('option').first()).toContainText('Beispiel AG');
		await page.keyboard.press('Enter');
		await expect(mode(page)).toContainText('INSERT');
		await page.keyboard.press('Escape');
		await expect(mode(page)).toContainText('NORMAL');
		await saved(page);
		expect(await stored(page, entry.id)).toBe(`Projekt siehe [Core-Wechsel Nord](desk:${target.id})`);

		// Escape closes the list and keeps the text (and leaves insert mode, as in Vim).
		await page.keyboard.type('A [[Core');
		await expect(list).toBeVisible();
		await page.keyboard.press('Escape');
		await expect(list).toHaveCount(0);
		await expect(mode(page)).toContainText('NORMAL');
		await saved(page);
		expect(await stored(page, entry.id)).toBe(`Projekt siehe [Core-Wechsel Nord](desk:${target.id}) [[Core`);

		// On the cursor line a link opens with Ctrl+click.
		await page.locator('.cm-link', { hasText: 'Core-Wechsel Nord' }).click({ modifiers: ['Control'] });
		await expect(page).toHaveURL(new RegExp(`/m/desk/note/${target.id}$`));
	} finally {
		await setVim(page, false);
	}
});

test('Ctrl+V pastes a clipboard image in every Vim mode', async ({ page, context }) => {
	await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: BASE });
	await setVim(page, true);
	try {
		const entry = await open(page, '');
		await page.evaluate(async (base64) => {
			const raw = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
			await navigator.clipboard.write([new ClipboardItem({ 'image/png': new Blob([raw], { type: 'image/png' }) })]);
		}, PNG.toString('base64'));
		const pictures = content(page).getByRole('img');
		await content(page).focus();
		await page.keyboard.press('Control+v');
		await expect(pictures).toHaveCount(1);
		// The Vim plugin itself switches to insert mode after a paste in normal mode.
		await expect(mode(page)).toContainText('INSERT');
		await page.keyboard.press('Control+v');
		await expect(pictures).toHaveCount(2);
		await saved(page);
		expect(await stored(page, entry.id)).toMatch(/^(!\[\]\(images\/[0-9a-f]{64}\.png\)){2}$/);
	} finally {
		await setVim(page, false);
	}
});
