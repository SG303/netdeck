import { readFileSync } from 'node:fs';
import { expect, test as base, type Page } from '@playwright/test';

import { BASE, Server } from './server';

const API = `${BASE}/api/m/sketch`;
const HEADERS = { Origin: BASE };

interface Entry {
	id: string;
	title: string;
	revision: number;
	scene: { elements: { type: string; text?: string; x: number }[]; files: Record<string, { name: string; type: string }> };
}

const server = new Server();
base.beforeAll(() => server.start());
base.afterAll(() => server.stop());

// Every test fails on a request to another origin, a CSP violation or a page error.
const test = base.extend<{ saves: string[] }>({
	saves: [
		async ({ context }, use) => {
			const problems: string[] = [];
			const saves: string[] = [];
			context.on('request', (request) => {
				const url = request.url();
				if (!url.startsWith(BASE) && !/^(data|blob):/.test(url)) problems.push(`request ${url}`);
				if (['PUT', 'POST'].includes(request.method()) && url.startsWith(`${API}/entries`)) saves.push(url);
			});
			context.on('console', (message) => {
				if (message.text().includes('Content Security Policy')) problems.push(message.text());
			});
			context.on('weberror', (error) => problems.push(`page error ${error.error().message}`));
			// Stands in for the native save dialog and keeps the written bytes.
			await context.addInitScript(() => {
				const store = window as unknown as { saved: number[] | null; suggested: string; showSaveFilePicker: unknown };
				store.saved = null;
				store.showSaveFilePicker = (options: { suggestedName: string }) => {
					store.suggested = options.suggestedName;
					let content = new Blob();
					const file = {
						write: async (data: Blob | Promise<Blob>) => void (content = await data),
						close: async () => void (store.saved = Array.from(new Uint8Array(await content.arrayBuffer())))
					};
					return Promise.resolve({ createWritable: () => Promise.resolve(file) });
				};
			});
			await use(saves);
			expect(problems).toEqual([]);
		},
		{ auto: true }
	]
});

const canvas = (page: Page) => page.locator('canvas.interactive');
const state = (page: Page) => page.getByRole('status').filter({ hasText: /^(Gespeichert|Speichert …|Nicht gespeichert)$/ });
const saved = (page: Page) => expect(state(page)).toHaveText('Gespeichert');
const idOf = (page: Page) => page.url().split('/').pop()!;

async function entryOf(page: Page, id = idOf(page)): Promise<Entry> {
	return (await (await page.request.get(`${API}/entries/${id}`)).json()) as Entry;
}

const list = async (page: Page, q = '') =>
	(await (await page.request.get(`${API}/entries?q=${encodeURIComponent(q)}`)).json()) as Entry[];

async function open(page: Page, id = 'new') {
	await page.goto(`/m/sketch/${id}`);
	await expect(canvas(page)).toBeVisible();
}

/** Draws a rectangle relative to the middle of the canvas. */
async function draw(page: Page, x = 0, y = 0) {
	const box = (await canvas(page).boundingBox())!;
	const from = { x: box.x + box.width / 2 + x, y: box.y + box.height / 2 + y };
	await page.locator('[data-testid="toolbar-rectangle"]').locator('..').click();
	await page.mouse.move(from.x, from.y);
	await page.mouse.down();
	await page.mouse.move(from.x + 90, from.y + 50, { steps: 4 });
	await page.mouse.up();
}

async function write(page: Page, text: string, x = -150, y = 120) {
	const box = (await canvas(page).boundingBox())!;
	await page.keyboard.press('t');
	await page.mouse.click(box.x + box.width / 2 + x, box.y + box.height / 2 + y);
	await page.keyboard.type(text);
	await page.keyboard.press('Escape');
	await page.keyboard.press('Escape');
}

/** Pastes a picture of the given size and returns its bytes. */
async function pastePicture(page: Page, width: number, height: number) {
	const box = (await canvas(page).boundingBox())!;
	await page.mouse.move(box.x + box.width / 2 + 200, box.y + box.height / 2);
	await page.evaluate(
		async ([w, h]) => {
			const picture = new OffscreenCanvas(w, h);
			const context = picture.getContext('2d')!;
			context.fillStyle = '#d1403a';
			context.fillRect(0, 0, w, h);
			const file = new File([await picture.convertToBlob()], 'shot.png', { type: 'image/png' });
			const data = new DataTransfer();
			data.items.add(file);
			document.dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true }));
		},
		[width, height]
	);
}

async function seed(page: Page, title: string, more: Record<string, unknown> = {}): Promise<Entry> {
	const id = `00000000-0000-4000-8000-${Math.random().toString(16).slice(2, 14).padEnd(12, '0')}`;
	const response = await page.request.post(`${API}/entries`, {
		headers: HEADERS,
		data: { id, title, session: 'seed', elements: [shape('a', 0)], ...more }
	});
	expect(response.status()).toBe(201);
	return (await response.json()) as Entry;
}

const shape = (id: string, x: number) => ({
	id, x, y: 0, width: 120, height: 60, type: 'rectangle', angle: 0, strokeColor: '#1e1e1e',
	backgroundColor: '#a5d8ff', fillStyle: 'solid', strokeWidth: 2, strokeStyle: 'solid', roughness: 1,
	opacity: 100, groupIds: [], frameId: null, roundness: null, seed: 1, version: 1, versionNonce: x + 1,
	isDeleted: false, boundElements: null, updated: 1, link: null, locked: false, index: 'a0'
});

async function exportAs(page: Page, format: 'PNG' | 'SVG'): Promise<Buffer> {
	await page.getByRole('button', { name: 'Exportieren', exact: true }).click();
	await page.getByRole('menuitem', { name: 'Bild (PNG, SVG)' }).click();
	const button = page.getByRole('button', { name: `Als ${format} exportieren` });
	await button.click();
	// evaluate() instead of waitForFunction(), which the CSP blocks.
	const read = () => page.evaluate(() => (window as unknown as { saved: number[] | null }).saved);
	await expect.poll(read, { timeout: 10_000 }).not.toBeNull();
	const file = Buffer.from((await read())!);
	await page.evaluate(() => ((window as unknown as { saved: number[] | null }).saved = null));
	await page.locator('.Modal__background').click({ position: { x: 5, y: 5 } });
	await expect(button).toBeHidden();
	return file;
}

/** Color of the first pixel of an image. */
const corner = (page: Page, png: Buffer) =>
	page.evaluate(async (url) => {
		const image = new Image();
		image.src = url;
		await image.decode();
		const context = new OffscreenCanvas(1, 1).getContext('2d')!;
		context.drawImage(image, 0, 0);
		return Array.from(context.getImageData(0, 0, 1, 1).data);
	}, `data:image/png;base64,${png.toString('base64')}`);

test('a drawing with text and a picture survives a reload, is found and exported in full', async ({ page }) => {
	await page.emulateMedia({ colorScheme: 'dark' });
	await page.goto('/m/sketch');
	await page.getByRole('link', { name: 'Neue Skizze' }).first().click();
	await expect(canvas(page)).toBeVisible();
	await expect(page.getByLabel('Titel')).toHaveValue(/^Skizze \d\d\.\d\d\.\d{4}, \d\d:\d\d$/);
	await draw(page);
	await write(page, 'Zürich Core-Switch');
	await pastePicture(page, 5000, 60);
	await page.getByLabel('Titel').fill('Umbau Rechenzentrum');
	await page.getByLabel('Kunde').fill('Beispiel AG');
	await expect(page).toHaveURL(/\/m\/sketch\/[0-9a-f-]{36}$/);
	await expect.poll(async () => Object.keys((await entryOf(page)).scene.files).length).toBe(1);
	await saved(page);

	await page.reload();
	await expect(page.getByLabel('Titel')).toHaveValue('Umbau Rechenzentrum');
	const stored = await entryOf(page);
	expect(stored.scene.elements.map((e) => e.type).sort()).toEqual(['image', 'rectangle', 'text']);
	// Screenshots keep their full resolution.
	const [image] = Object.values(stored.scene.files);
	const raw = await (await page.request.get(`${API}/images/${image.name}`)).body();
	expect(raw.readUInt32BE(16)).toBe(5000);

	// Light on paper although the app is dark, and complete.
	const png = await exportAs(page, 'PNG');
	expect(await corner(page, png)).toEqual([255, 255, 255, 255]);
	expect(await page.evaluate(() => (window as unknown as { suggested: string }).suggested)).toBe('Umbau Rechenzentrum.png');
	const svg = (await exportAs(page, 'SVG')).toString();
	expect(svg.includes('Zürich Core-Switch')).toBe(true);
	expect(svg.includes('data:image/png;base64')).toBe(true);
	expect(/font-family: Excalifont; src: url\(data:font\/woff2;base64,\w/.test(svg)).toBe(true);

	const download = page.waitForEvent('download');
	await page.getByRole('button', { name: 'Exportieren', exact: true }).click();
	await page.getByRole('menuitem', { name: 'Excalidraw-Datei' }).click();
	expect((await download).suggestedFilename()).toBe('Umbau Rechenzentrum.excalidraw');
	const file = readFileSync(await (await download).path());

	await page.getByRole('link', { name: 'Skizzen', exact: true }).first().click();
	const sheets = page.getByRole('list', { name: 'Skizzen' }).getByRole('link');
	await page.getByLabel('Skizzen durchsuchen').fill('core-switch beispiel');
	await expect(sheets).toHaveCount(1);
	await expect(sheets.locator('img')).toHaveJSProperty('complete', true);
	expect(await sheets.locator('img').evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(100);
	await page.getByLabel('Skizzen durchsuchen').fill('gibt es nicht');
	await expect(page.getByText('Keine Skizze passt zur Suche.')).toBeVisible();

	await page.getByLabel('Excalidraw-Datei').setInputFiles({ name: 'Kopie.excalidraw', mimeType: 'application/json', buffer: file });
	await expect(page.getByLabel('Titel')).toHaveValue('Kopie');
	const again = await entryOf(page);
	// Reading a file only fills in empty lists.
	const plain = (e: Entry) => e.scene.elements.map((element) => ({ ...element, boundElements: null }));
	expect(plain(again)).toEqual(plain(stored));
	expect(Object.values(again.scene.files)).toEqual(Object.values(stored.scene.files));
});

test('unreadable files are refused in place', async ({ page }) => {
	await page.goto('/m/sketch');
	const before = (await list(page)).length;
	await page.getByLabel('Excalidraw-Datei').setInputFiles({ name: 'notizen.json', mimeType: 'application/json', buffer: Buffer.from('{"a":1}') });
	await expect(page.getByRole('alert')).toHaveText('«notizen.json» ist keine lesbare Excalidraw-Datei.');
	expect(await list(page)).toHaveLength(before);
});

test('looking stores nothing, leaving right after a change stores it', async ({ page, saves }) => {
	const before = (await list(page)).length;
	await open(page);
	await page.getByLabel('Titel').fill('Nur ein Titel');
	await page.waitForTimeout(1500);
	await page.getByRole('link', { name: 'Skizzen', exact: true }).first().click();
	await expect(page).toHaveURL(/\/m\/sketch$/);

	const sketch = await seed(page, 'Bestand');
	await open(page, sketch.id);
	const box = (await canvas(page).boundingBox())!;
	await page.mouse.move(box.x + 200, box.y + 200);
	await page.mouse.wheel(0, 200);
	await page.waitForTimeout(1500);
	expect(saves).toEqual([]);
	expect(await list(page)).toHaveLength(before + 1);

	await draw(page, 150, 100);
	await page.getByRole('link', { name: 'Start', exact: true }).click();
	await expect(page).toHaveURL(`${BASE}/`);
	expect((await entryOf(page, sketch.id)).scene.elements).toHaveLength(2);

	await open(page);
	await draw(page);
	await page.getByRole('link', { name: 'Start', exact: true }).click();
	await expect(page).toHaveURL(`${BASE}/`);
	expect(await list(page)).toHaveLength(before + 2);
});

test('an earlier state comes back, and so does the one it replaced', async ({ page }) => {
	const sketch = await seed(page, 'Stände');
	await open(page, sketch.id);
	await page.getByRole('button', { name: 'Ältere Stände' }).click();
	const panel = page.getByRole('complementary', { name: 'Ältere Stände' });
	await expect(panel.getByText('Noch keine.')).toBeVisible();
	await draw(page, 60, 80);
	await expect(panel.getByRole('listitem')).toHaveCount(1);
	await saved(page);
	await panel.getByRole('button', { name: 'Wiederherstellen' }).click();
	await expect(panel.getByRole('listitem')).toHaveCount(2);
	expect((await entryOf(page)).scene.elements).toHaveLength(1);
	await panel.getByRole('button', { name: 'Wiederherstellen' }).first().click();
	await expect.poll(async () => (await entryOf(page)).scene.elements.length).toBe(2);
	// Drawing goes on from the restored state, with the tool keys although a button has the focus.
	await write(page, 'weiter', -100, -160);
	await expect.poll(async () => (await entryOf(page)).scene.elements.length).toBe(3);
});

test('a clean tab follows, unsaved changes are kept as a copy', async ({ page, context }) => {
	const sketch = await seed(page, 'Zwei Fenster');
	await open(page, sketch.id);
	const other = await context.newPage();
	await open(other, sketch.id);
	await draw(page, 60, 80);
	await expect.poll(async () => (await entryOf(page)).scene.elements.length).toBe(2);
	await saved(page);
	// The other tab shows the change: its next save contains both shapes.
	await other.waitForTimeout(500);
	await other.getByLabel('Titel').fill('Zwei Fenster, neu');
	await expect(page.getByLabel('Titel')).toHaveValue('Zwei Fenster, neu');
	expect((await entryOf(page)).scene.elements).toHaveLength(2);

	// While this tab cannot save, the other one is faster.
	await page.route('**/api/m/sketch/entries/*', (route) =>
		route.request().method() === 'PUT' ? route.abort() : route.continue()
	);
	await draw(page, -160, -120);
	await expect(page.getByText('netdeck antwortet nicht.')).toBeVisible();
	page.once('dialog', (dialog) => void dialog.dismiss());
	await page.getByRole('link', { name: 'Start', exact: true }).click();
	await expect(page).toHaveURL(new RegExp(sketch.id));
	await draw(other, 160, 120);
	await expect(page.getByRole('button', { name: 'Meine als Kopie speichern' })).toBeVisible();
	await page.unroute('**/api/m/sketch/entries/*');
	await page.getByRole('button', { name: 'Meine als Kopie speichern' }).click();
	await expect(page.getByLabel('Titel')).toHaveValue('Zwei Fenster, neu (Kopie)');
	await expect(page).not.toHaveURL(new RegExp(sketch.id));
	expect((await entryOf(page)).scene.elements).toHaveLength(3);
	expect((await entryOf(other)).scene.elements).toHaveLength(3);
	expect((await entryOf(page)).scene.elements.map((e) => e.x)).not.toEqual(
		(await entryOf(other)).scene.elements.map((e) => e.x)
	);
});

test('own shapes stay in the library next to the network icons', async ({ page }) => {
	const sketch = await seed(page, 'Bibliothek');
	await open(page, sketch.id);
	await canvas(page).click({ position: { x: 5, y: 300 } });
	await page.keyboard.press('Control+a');
	await page.locator('.sidebar-trigger').click();
	await expect(page.getByText('Netzwerk-Symbole')).toBeVisible();
	const units = page.locator('.library-unit__active');
	await expect(units).toHaveCount(11); // ten icons and the selected shape as an offer
	await expect(page.locator('.library-menu-browse-button')).toBeHidden();
	// It pulses, so it never counts as stable.
	await page.locator('.library-unit__adder').click({ force: true });
	await expect
		.poll(async () => ((await (await page.request.get(`${API}/library`)).json()) as unknown[]).length)
		.toBe(1);
	await page.reload();
	await page.locator('.sidebar-trigger').click();
	await expect(units).toHaveCount(11);
	expect((await (await page.request.get(`${API}/library`)).json()) as unknown[]).toHaveLength(1);
});

test('deleting asks first; an open tab offers to keep the drawing', async ({ page, context }) => {
	const sketch = await seed(page, 'Weg damit');
	await open(page, sketch.id);
	const other = await context.newPage();
	await open(other, sketch.id);
	await page.getByRole('button', { name: 'Weitere Aktionen' }).click();
	await page.getByRole('menuitem', { name: 'Löschen' }).click();
	// The canvas behind the question does not react to keys.
	await page.keyboard.press('Control+a');
	await page.keyboard.press('Delete');
	await expect(page.getByRole('status').filter({ hasText: 'Gespeichert' })).toBeVisible();
	await page.getByRole('dialog').getByRole('button', { name: 'Löschen' }).click();
	await expect(page).toHaveURL(/\/m\/sketch$/);
	expect(await list(page, 'Weg damit')).toEqual([]);
	await other.getByRole('button', { name: 'Als neue Skizze speichern' }).click();
	await expect(other).not.toHaveURL(new RegExp(sketch.id));
	expect(await list(page, 'Weg damit')).toHaveLength(1);
	await page.goto(`/m/sketch/${sketch.id}`);
	await expect(page.getByRole('heading', { name: 'Skizze nicht gefunden' })).toBeVisible();
});

test('the overview stays fluid with 200 sketches, without loading the editor', async ({ page }) => {
	const scripts: number[] = [];
	page.on('response', (response) => {
		if (response.url().endsWith('.js')) void response.body().then((b) => scripts.push(b.length), () => {});
	});
	await page.goto('/m/sketch');
	const preview = await page.evaluate(() => {
		const sheet = document.createElement('canvas');
		sheet.width = 640;
		sheet.height = 400;
		sheet.getContext('2d')!.fillRect(100, 100, 300, 150);
		return sheet.toDataURL('image/webp').split(',')[1];
	});
	const existing = (await list(page)).length;
	const elements = Array.from({ length: 60 }, (_, i) => shape(`s${i}`, i * 10));
	for (let i = 0; i < 200; i++) await seed(page, `Topologie ${i} 192.0.2.${i}`, { preview, elements });
	await page.reload();
	const sheets = page.getByRole('list', { name: 'Skizzen' }).getByRole('link');
	await expect(sheets).toHaveCount(200 + existing);
	const slowest = await page.evaluate(async () => {
		const view = document.querySelector('.page')!;
		let last = performance.now();
		let worst = 0;
		for (let i = 0; i < 60; i++) {
			view.scrollTop += 150;
			await new Promise(requestAnimationFrame);
			worst = Math.max(worst, performance.now() - last);
			last = performance.now();
		}
		return worst;
	});
	expect(slowest).toBeLessThan(250);
	const start = Date.now();
	await page.getByLabel('Skizzen durchsuchen').fill('192.0.2.150');
	await expect(sheets).toHaveCount(1);
	expect(Date.now() - start).toBeLessThan(1500);
	expect(Math.max(...scripts)).toBeLessThan(700_000);
	await sheets.click();
	await expect(canvas(page)).toBeVisible();
	expect(Math.max(...scripts)).toBeGreaterThan(1_000_000);
});
