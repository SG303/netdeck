import { readFileSync } from 'node:fs';
import { expect, type Page } from '@playwright/test';

import { BASE, Server } from './server';
import { API, canvas, corner, draw, entryOf, exportAs, list, openSketch, pastePicture, saved, seed, shape, test, type Entry, write } from './sketch';

const server = new Server();
test.beforeAll(() => server.start());
test.afterAll(() => server.close());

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
	await openSketch(page);
	await page.getByLabel('Titel').fill('Nur ein Titel');
	await page.waitForTimeout(1500);
	await page.getByRole('link', { name: 'Skizzen', exact: true }).first().click();
	await expect(page).toHaveURL(/\/m\/sketch$/);

	const sketch = await seed(page, 'Bestand');
	await openSketch(page, sketch.id);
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

	await openSketch(page);
	await draw(page);
	await page.getByRole('link', { name: 'Start', exact: true }).click();
	await expect(page).toHaveURL(`${BASE}/`);
	expect(await list(page)).toHaveLength(before + 2);
});

test('an earlier state comes back, and so does the one it replaced', async ({ page }) => {
	const sketch = await seed(page, 'Stände');
	await openSketch(page, sketch.id);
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
	// netdeck has restored before the page shows it; until then the canvas is locked.
	await expect(panel.getByRole('button', { name: 'Wiederherstellen' }).first()).toBeEnabled();
	// Drawing goes on from the restored state, with the tool keys although a button has the focus.
	await write(page, 'weiter', -100, -160);
	await expect.poll(async () => (await entryOf(page)).scene.elements.length).toBe(3);
});

/** Restoring is under way: netdeck has done it, the page has no answer yet. Call the result to send one. */
async function restoreSlowly(page: Page, answer: 'ok' | 'fails') {
	const sketch = await seed(page, 'Langsam');
	await openSketch(page, sketch.id);
	await page.getByRole('button', { name: 'Ältere Stände' }).click();
	const panel = page.getByRole('complementary', { name: 'Ältere Stände' });
	// Drawing only once the panel has taken its room.
	await expect(panel.getByText('Noch keine.')).toBeVisible();
	await draw(page, 60, 80);
	await expect(panel.getByRole('listitem')).toHaveCount(1);
	await saved(page);

	let send!: () => void;
	const gate = new Promise<void>((ok) => (send = ok));
	let asked = false;
	await page.route('**/restore', async (route) => {
		const response = answer === 'ok' ? await route.fetch() : null;
		asked = true;
		await gate;
		if (response) await route.fulfill({ response });
		else await route.fulfill({ status: 500, json: { detail: 'Wiederherstellen ging schief.' } });
	});
	await panel.getByRole('button', { name: 'Wiederherstellen' }).click();
	await expect.poll(() => asked).toBe(true);
	return { panel, send };
}

/** The drawing area around the middle, without toolbar and panels. */
async function sheet(page: Page) {
	const box = (await canvas(page).boundingBox())!;
	const clip = { x: box.x + box.width / 2 - 100, y: box.y + box.height / 2 - 180, width: 250, height: 350 };
	return page.screenshot({ clip });
}

/** Everything that changes a drawing: mouse, tool keys, text, editing keys, paste. */
async function meddle(page: Page) {
	const box = (await canvas(page).boundingBox())!;
	const x = box.x + box.width / 2;
	const y = box.y + box.height / 2;
	const drag = async () => {
		await page.mouse.move(x - 80, y - 150);
		await page.mouse.down();
		await page.mouse.move(x + 20, y - 100, { steps: 4 });
		await page.mouse.up();
	};
	await page.keyboard.press('r');
	await drag();
	await page.keyboard.press('t');
	await page.mouse.click(x - 50, y - 130);
	await page.keyboard.type('weiter');
	await page.keyboard.press('Escape');
	await page.keyboard.press('Escape');
	await page.keyboard.press('Control+a');
	await page.keyboard.press('Shift+ArrowLeft');
	await page.keyboard.press('Delete');
	await page.keyboard.press('Control+z');
	await page.mouse.move(x, y - 120);
	await page.evaluate(() => {
		const data = new DataTransfer();
		data.setData('text/plain', 'eingefügt');
		(document.activeElement ?? document.body).dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true }));
	});
	await pastePicture(page, 60, 60);
}

test('nothing is taken in while an earlier state is on its way, so nothing gets lost', async ({ page }) => {
	const { panel, send } = await restoreSlowly(page, 'ok');
	const before = await sheet(page);
	await meddle(page);
	await page.waitForTimeout(500);
	await expect(page.locator('textarea[data-type="wysiwyg"]')).toHaveCount(0);
	expect((await sheet(page)).equals(before)).toBe(true);
	await expect(panel.getByRole('button', { name: 'Wiederherstellen' })).toBeDisabled();
	await expect(page.getByLabel('Titel')).not.toBeEditable();

	send();
	await expect(page.getByText('Stand wiederhergestellt')).toBeVisible();
	await expect(panel.getByRole('button', { name: 'Wiederherstellen' }).first()).toBeEnabled();
	await expect(page.getByLabel('Titel')).toBeEditable();
	expect((await entryOf(page)).scene.elements).toHaveLength(1);
	await write(page, 'weiter', -100, -160);
	await expect.poll(async () => (await entryOf(page)).scene.elements.length).toBe(2);
});

test('a restore that fails leaves the drawing as it is and free to edit', async ({ page }) => {
	const { panel, send } = await restoreSlowly(page, 'fails');
	send();
	await expect(page.getByText('Wiederherstellen ging schief.')).toBeVisible();
	await expect(panel.getByRole('button', { name: 'Wiederherstellen' })).toBeEnabled();
	await write(page, 'weiter', -100, -160);
	await expect.poll(async () => (await entryOf(page)).scene.elements.length).toBe(3);
});

test('a clean tab follows, unsaved changes are kept as a copy', async ({ page, context }) => {
	const sketch = await seed(page, 'Zwei Fenster');
	await openSketch(page, sketch.id);
	const other = await context.newPage();
	await openSketch(other, sketch.id);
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
	await page.getByRole('link', { name: 'Start', exact: true }).click();
	const question = page.getByRole('dialog', { name: 'Änderungen verwerfen?' });
	await question.getByRole('button', { name: 'Abbrechen' }).click();
	await expect(question).toHaveCount(0);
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
	await openSketch(page, sketch.id);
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
	await openSketch(page, sketch.id);
	const other = await context.newPage();
	await openSketch(other, sketch.id);
	await page.getByRole('button', { name: 'Weitere Aktionen' }).click();
	await page.getByRole('menuitem', { name: 'Löschen' }).click();
	// The canvas behind the question does not react to keys.
	await page.keyboard.press('Control+a');
	await page.keyboard.press('Delete');
	await expect(page.getByRole('status').filter({ hasText: 'Gespeichert' })).toBeVisible();
	await page.getByRole('dialog').getByRole('button', { name: 'Löschen' }).click();
	await expect(page).toHaveURL(/\/m\/sketch$/);
	expect(await list(page, 'Weg damit')).toEqual([]);
	await other.getByRole('button', { name: 'Skizze behalten' }).click();
	// It keeps its ID, so notes that show it find it again.
	await expect.poll(async () => (await list(page, 'Weg damit')).map((e) => e.id)).toEqual([sketch.id]);
	await page.goto('/m/sketch/0b9f2a1c-1111-4222-8333-444455556666');
	await expect(page.getByRole('heading', { name: 'Skizze nicht gefunden' })).toBeVisible();
});

test('the overview stays fluid with 200 sketches, without loading the editor', async ({ page }) => {
	// Sketches of the other tests may lack a preview, which only the editor can draw.
	await page.goto('/m/sketch');
	const complete = async () => ((await list(page)) as unknown as { preview: boolean }[]).every((s) => s.preview);
	await expect.poll(complete, { timeout: 15_000 }).toBe(true);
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

test('saving and resetting tool defaults affects only new shapes', async ({ page, saves }) => {
	await openSketch(page);
	await page.locator('[data-testid="toolbar-rectangle"]').locator('..').click();
	await page.locator('input[name="sloppiness"]').first().locator('..').click();
	await page.locator('input[name="strokeStyle"]').nth(1).locator('..').click();
	await page.keyboard.press('t');
	await page.getByTestId('fontSize-large').locator('..').click();
	const action = async (name: string) => {
		await page.getByRole('button', { name: 'Weitere Aktionen', exact: true }).click();
		const result = page.waitForResponse((r) => r.url() === API + '/style' && r.request().method() === 'PUT');
		await page.getByRole('menuitem', { name }).click();
		expect((await result).ok()).toBe(true);
	};
	await action('Als Standard speichern');
	expect(saves).toEqual([]);
	await openSketch(page);
	await draw(page);
	await expect(page).toHaveURL(/\/m\/sketch\/[0-9a-f-]{36}$/);
	await saved(page);
	expect((await entryOf(page)).scene.elements[0]).toMatchObject({ roughness: 0, strokeStyle: 'dashed' });
	await write(page, 'Core');
	await expect.poll(async () => (await entryOf(page)).scene.elements[1]).toMatchObject({ fontSize: 28 });
	await action('Standard zurücksetzen');
	await expect(page.getByText('Standard zurückgesetzt', { exact: true })).toBeVisible();
	await draw(page, 180);
	await expect.poll(async () => (await entryOf(page)).scene.elements).toMatchObject([
		{ roughness: 0, strokeStyle: 'dashed' },
		{ type: 'text', fontSize: 28 },
		{ roughness: 1, strokeStyle: 'solid' }
	]);
});
