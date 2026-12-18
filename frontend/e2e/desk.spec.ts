// Desk editor spike (issue #25, stage 0): proves the editor in the built UI.
import { expect, test as base, type Page } from '@playwright/test';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { BASE, Server } from './server';

const server = new Server();
const NOTE = '/api/m/desk/note';
const SAMPLE = readFileSync(
	resolve(import.meta.dirname, '..', '..', 'src/netdeck/modules/desk/sample.md'),
	'utf-8'
).replaceAll('\r\n', '\n');
const PNG = Buffer.from(
	'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==',
	'base64'
);
const PNG_PATH = `images/${createHash('sha256').update(PNG).digest('hex')}.png`;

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
				if (request.method() === 'PUT' && url.pathname === NOTE) {
					guard.saves.push((request.postDataJSON() as { body: string }).body);
				}
			});
			page.on('console', (msg) => {
				if (msg.text().includes('Content Security Policy')) problems.push(msg.text());
			});
			page.on('pageerror', (error) => problems.push(`page error: ${error.message}`));
			await page.addInitScript(() => {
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

async function stored(page: Page): Promise<string> {
	return ((await (await page.request.get(NOTE)).json()) as { body: string }).body;
}

async function open(page: Page, body: string): Promise<void> {
	const response = await page.request.put(NOTE, { data: { body }, headers: { Origin: BASE } });
	expect(response.ok()).toBe(true);
	await page.goto('/m/desk');
	await expect(content(page)).toBeVisible();
}

/** Puts the cursor at the end of the document and waits for the save state. */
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

test('live preview hides markup except on the cursor line', async ({ page }) => {
	await open(page, SAMPLE);
	const heading = page.locator('.cm-h1');
	await expect(heading).toHaveText('Switch-Migration Beispiel AG');
	await expect(line(page, 'Termin mit')).toHaveText(
		'Termin mit Beispiel AG am Donnerstag. Der Hostname sw_core_01 bleibt, sw_access_12 wird ersetzt. VLAN 30 entfällt.'
	);
	await expect(page.locator('.cm-strong', { hasText: 'Beispiel AG' })).toHaveCSS('font-weight', '650');
	await expect(page.locator('.cm-em')).toHaveText('Donnerstag');
	await expect(page.locator('.cm-inline-code')).toHaveText('sw_access_12');

	await heading.click();
	await expect(heading).toHaveText('# Switch-Migration Beispiel AG');
	await expect(line(page, 'Termin mit')).not.toContainText('**');
	await page.keyboard.press('ArrowDown');
	await page.keyboard.press('ArrowDown');
	await expect(heading).toHaveText('Switch-Migration Beispiel AG');
	await expect(line(page, 'Termin mit')).toContainText('**Beispiel AG** am *Donnerstag*');

	// Lists: bullets replace the marker, numbers stay, nesting indents the text.
	await expect(line(page, 'Rack A zuerst')).toHaveText('•Rack A zuerst');
	await expect(line(page, 'Abnahme')).toHaveText('10.Abnahme');

	// Code and tables keep their text; code is monospaced.
	const code = line(page, 'kein Fett');
	await expect(code).toHaveText(' description ** kein Fett ** sw_core_01');
	expect(await code.evaluate((el) => getComputedStyle(el).fontFamily)).toContain('monospace');
	await expect(line(page, 'keine Aufgabe').getByRole('checkbox')).toHaveCount(0);
	await expect(line(page, '192.0.2.10')).toHaveText('| sw_core   | 192.0.2.10   | **aktiv** |');
});

test('checkboxes, links and foreign content', async ({ page, guard }) => {
	await open(page, SAMPLE);
	const item = line(page, 'Firmware prüfen');
	await item.getByRole('checkbox').click();
	await expect(item.getByRole('checkbox')).toBeChecked();
	await saved(page);
	const checked = SAMPLE.replace('  - [ ] Firmware', '  - [x] Firmware');
	await expect.poll(() => stored(page)).toBe(checked);
	await item.getByRole('checkbox').click();
	await expect(item.getByRole('checkbox')).not.toBeChecked();
	await expect.poll(() => stored(page)).toBe(SAMPLE);

	// Remote images, other schemes and raw HTML stay text.
	const editor = content(page);
	await line(page, 'Fremdes Bild').scrollIntoViewIfNeeded();
	await expect(line(page, 'Fremdes Bild')).toHaveText('![Fremdes Bild](https://example.com/extern.png)');
	await expect(line(page, 'javascript:')).toHaveText('[Skript](javascript:alert(1))');
	await expect(line(page, 'onerror')).toHaveText('<img src="https://example.com/html.png" onerror="alert(1)">');
	// CodeMirror puts empty <img class="cm-widgetBuffer"> elements around widgets.
	await expect(editor.locator('img[src], script, iframe')).toHaveCount(0);

	const links = editor.locator('.cm-link');
	await expect(links).toHaveText(['Herstellerdoku', 'Task Lieferfrist', 'https://example.com/direkt']);
	await links.nth(1).click();
	await expect(page).toHaveURL(/\/m\/desk\?note=3f0c2a44-5a0e-4d0c-9d5e-0a1b2c3d4e5f$/);
	expect(guard.requests.filter((url) => url.includes('example.com'))).toEqual([]);
});

test('opening and closing never writes; an edit changes only its character', async ({ page, guard }) => {
	await open(page, SAMPLE.replaceAll('\n', '\r\n'));
	expect(await stored(page)).toBe(SAMPLE);

	// Look around: cursor through the whole note, scrolling, Vim on and off.
	await content(page).focus();
	await page.keyboard.press('Control+End');
	await page.keyboard.press('Control+Home');
	for (let i = 0; i < 60; i++) await page.keyboard.press('ArrowDown');
	const vim = page.getByRole('switch', { name: 'Vim-Modus' });
	await vim.click();
	await page.keyboard.press('g');
	await page.keyboard.press('g');
	await vim.click();
	await page.waitForTimeout(1500); // longer than the autosave delay
	await page.getByRole('link', { name: 'Start', exact: true }).click();
	await expect(page).toHaveURL(/\/$/);
	expect(guard.saves).toEqual([]);
	expect(await stored(page)).toBe(SAMPLE);

	await page.goto('/m/desk');
	await line(page, 'Termin mit').click();
	await page.keyboard.press('End');
	await page.keyboard.type('!');
	await expect.poll(() => guard.saves.length).toBe(1);
	await saved(page);
	const at = SAMPLE.indexOf('entfällt.~~') + 'entfällt.~~'.length;
	const expected = `${SAMPLE.slice(0, at)}!${SAMPLE.slice(at)}`;
	expect(guard.saves).toEqual([expected]);
	expect(Buffer.from(await stored(page))).toEqual(Buffer.from(expected));
	await page.keyboard.press('Control+z');
	await expect.poll(() => stored(page)).toBe(SAMPLE);
});

test('Vim mode is optional and the Desk shortcuts work in every mode', async ({ page }) => {
	await open(page, '');
	await toEnd(page);
	await page.keyboard.type('ihello');
	await expect(content(page)).toHaveText('ihello');
	await page.keyboard.press('Control+a');
	await page.keyboard.press('Delete');

	await page.getByRole('switch', { name: 'Vim-Modus' }).click();
	const mode = page.locator('.cm-vim-panel');
	const dialog = page.getByRole('dialog', { name: 'Neuer Task' });
	const shortcuts = async (label: string) => {
		await expect(mode).toContainText(label);
		await page.keyboard.press('Alt+n');
		await expect(dialog.getByRole('textbox', { name: 'Titel' })).toBeFocused();
		await page.keyboard.press('Escape');
		await expect(dialog).toBeHidden();
		await expect(content(page)).toBeFocused();
		await expect(mode).toContainText(label);

		// Alt+Q from outside, from inside and from an open dialog.
		for (const before of ['switch', 'editor', 'dialog']) {
			if (before === 'switch') await page.getByRole('switch', { name: 'Vim-Modus' }).focus();
			if (before === 'dialog') await page.keyboard.press('Alt+n');
			await page.keyboard.press('Alt+q');
			await expect(dialog).toBeHidden();
			await expect(content(page)).toBeFocused();
		}
		await expect(mode).toContainText(label);
		// Extra modifiers are not the shortcut (AltGr is Ctrl+Alt on Windows).
		for (const keys of ['Control+Alt+n', 'Alt+Shift+N', 'Alt+Meta+n']) await page.keyboard.press(keys);
		await expect(dialog).toBeHidden();
	};

	await page.keyboard.type('ihello');
	await expect(content(page)).toHaveText('hello');
	await shortcuts('INSERT');
	await page.keyboard.press('Escape');
	await shortcuts('NORMAL');
	await page.keyboard.press('v');
	await shortcuts('VISUAL');
	await page.keyboard.press('Escape');
	await expect(content(page)).toHaveText('hello');
	await saved(page);
	expect(await stored(page)).toBe('hello');

	// The mode survives a reload; Alt+Q opens the editor from any other page.
	await page.goto('/m/ping');
	await expect(page.getByRole('link', { name: 'Desk' })).toBeVisible();
	await page.keyboard.press('Alt+q');
	await expect(page).toHaveURL(/\/m\/desk$/);
	await expect(content(page)).toBeFocused();
	await expect(mode).toContainText('NORMAL');
});

test('jj leaves insert mode without leaving text behind', async ({ page }) => {
	await open(page, '');
	await page.getByRole('switch', { name: 'Vim-Modus' }).click();
	const mode = page.locator('.cm-vim-panel');
	await page.keyboard.type('iProjekt');
	await page.keyboard.type('jj');
	await expect(mode).toContainText('NORMAL');
	await expect(content(page)).toHaveText('Projekt');
	await saved(page);
	expect(await stored(page)).toBe('Projekt');
	// Escape still works.
	await page.keyboard.type('A Nord');
	await expect(mode).toContainText('INSERT');
	await page.keyboard.press('Escape');
	await expect(mode).toContainText('NORMAL');
	await saved(page);
	expect(await stored(page)).toBe('Projekt Nord');
});

test('images are pasted and dropped, stored unchanged and rendered', async ({ page, guard }) => {
	await open(page, 'Vorher\n\nNachher\n');
	await line(page, 'Vorher').click();
	await page.keyboard.press('End');
	await sendImage(page, 'paste', PNG);
	const picture = content(page).getByRole('img', { name: 'Bild' });
	await expect(picture).toHaveAttribute('src', `/api/m/desk/${PNG_PATH}`);
	await expect.poll(() => picture.evaluate((el: HTMLImageElement) => el.naturalWidth)).toBe(1);
	await page.keyboard.type(' danach');
	await saved(page);
	expect(await stored(page)).toBe(`Vorher![](${PNG_PATH}) danach\n\nNachher\n`);
	const served = await page.request.get(`/api/m/desk/${PNG_PATH}`);
	expect(await served.body()).toEqual(PNG);

	// Leaving the line hides the reference; the picture stays, also after a reload.
	await page.keyboard.press('Control+End');
	await expect(line(page, 'Vorher')).toHaveText('Vorher danach');
	await page.reload();
	await expect(picture).toBeVisible();

	await open(page, 'Erste Zeile\n');
	await sendImage(page, 'drop', PNG);
	await expect(picture).toBeVisible();
	await saved(page);
	await expect.poll(() => stored(page)).toContain(`![](${PNG_PATH})`);

	// Wrong content is refused and the text stays as it is.
	const before = await stored(page);
	await sendImage(page, 'paste', Buffer.from('kein Bild'));
	await expect(page.getByRole('alert')).toContainText('Kein lesbares Bild');
	await sendImage(page, 'drop', Buffer.from('%PDF-1.7'), 'application/pdf');
	await expect(page.getByRole('alert')).toContainText('Nur PNG, JPEG, WebP oder GIF');
	await expect(page.locator('.cm-pending')).toHaveCount(0);
	expect(await stored(page)).toBe(before);

	// Excel copies text plus a picture of it: the text is pasted.
	await toEnd(page);
	await sendImage(page, 'paste', PNG, 'image/png', 'Gi1/0/1\tsw_core');
	await saved(page);
	await expect.poll(() => stored(page)).toBe(`${before}Gi1/0/1\tsw_core`);
	expect(guard.requests.filter((url) => url.startsWith('blob:'))).toEqual([]);
});

test('Ctrl+V pastes a clipboard image in every Vim mode', async ({ page, context }) => {
	await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: BASE });
	await open(page, '');
	await page.evaluate(async (base64) => {
		const raw = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
		await navigator.clipboard.write([
			new ClipboardItem({ 'image/png': new Blob([raw], { type: 'image/png' }) })
		]);
	}, PNG.toString('base64'));
	const pictures = content(page).getByRole('img');
	await toEnd(page);
	await page.keyboard.press('Control+v');
	await expect(pictures).toHaveCount(1);
	await page.getByRole('switch', { name: 'Vim-Modus' }).click();
	await page.keyboard.press('Control+v');
	await expect(pictures).toHaveCount(2);
	// The Vim plugin itself switches to insert mode after a paste in normal mode.
	await expect(page.locator('.cm-vim-panel')).toContainText('INSERT');
	await page.keyboard.press('Control+v');
	await expect(pictures).toHaveCount(3);
	await saved(page);
	expect(await stored(page)).toMatch(/^(!\[\]\(images\/[0-9a-f]{64}\.png\)){3}$/);
});
