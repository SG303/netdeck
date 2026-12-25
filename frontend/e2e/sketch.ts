// Shared helpers for the sketch end-to-end tests.
import { expect, test as base, type Page } from '@playwright/test';

import { BASE } from './server';

export const API = `${BASE}/api/m/sketch`;
export const HEADERS = { Origin: BASE };

export interface Entry {
	id: string;
	title: string;
	revision: number;
	scene: { elements: { type: string; text?: string; x: number }[]; files: Record<string, { name: string; type: string }> };
}

// Every test fails on a request to another origin, a CSP violation or a page error.
export const test = base.extend<{ saves: string[] }>({
	saves: [
		async ({ context }, use) => {
			const problems: string[] = [];
			const saves: string[] = [];
			context.on('request', (request) => {
				const url = request.url();
				if (!url.startsWith(BASE) && !/^(data|blob):/.test(url)) problems.push(`request ${url}`);
				// Drawing a missing preview is no change of the sketch.
				const save = url.startsWith(`${API}/entries`) && !url.endsWith('/preview');
				if (['PUT', 'POST'].includes(request.method()) && save) saves.push(url);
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

export const canvas = (page: Page) => page.locator('canvas.interactive');
export const state = (page: Page) => page.getByRole('status').filter({ hasText: /^(Gespeichert|Speichert …|Nicht gespeichert)$/ });
export const saved = (page: Page) => expect(state(page)).toHaveText('Gespeichert');
export const idOf = (page: Page) => page.url().split('/').pop()!;

export async function entryOf(page: Page, id = idOf(page)): Promise<Entry> {
	return (await (await page.request.get(`${API}/entries/${id}`)).json()) as Entry;
}

export const list = async (page: Page, q = '') =>
	(await (await page.request.get(`${API}/entries?q=${encodeURIComponent(q)}`)).json()) as Entry[];

export async function openSketch(page: Page, id = 'new') {
	await page.goto(`/m/sketch/${id}`);
	await expect(canvas(page)).toBeVisible();
}

/** Draws a rectangle relative to the middle of the canvas. */
export async function draw(page: Page, x = 0, y = 0) {
	const box = (await canvas(page).boundingBox())!;
	const from = { x: box.x + box.width / 2 + x, y: box.y + box.height / 2 + y };
	await page.locator('[data-testid="toolbar-rectangle"]').locator('..').click();
	await page.mouse.move(from.x, from.y);
	await page.mouse.down();
	await page.mouse.move(from.x + 90, from.y + 50, { steps: 4 });
	await page.mouse.up();
}

export async function write(page: Page, text: string, x = -150, y = 120) {
	const box = (await canvas(page).boundingBox())!;
	await page.keyboard.press('t');
	await page.mouse.click(box.x + box.width / 2 + x, box.y + box.height / 2 + y);
	// Excalidraw focuses the text editor asynchronously after the canvas click.
	await expect(page.locator('textarea[data-type="wysiwyg"]')).toBeFocused();
	await page.keyboard.type(text);
	await page.keyboard.press('Escape');
	await page.keyboard.press('Escape');
}

/** Pastes a picture of the given size and returns its bytes. */
export async function pastePicture(page: Page, width: number, height: number) {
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

export async function seed(page: Page, title: string, more: Record<string, unknown> = {}): Promise<Entry> {
	const id = `00000000-0000-4000-8000-${Math.random().toString(16).slice(2, 14).padEnd(12, '0')}`;
	const response = await page.request.post(`${API}/entries`, {
		headers: HEADERS,
		data: { id, title, session: 'seed', elements: [shape('a', 0)], ...more }
	});
	expect(response.status()).toBe(201);
	return (await response.json()) as Entry;
}

export const shape = (id: string, x: number) => ({
	id, x, y: 0, width: 120, height: 60, type: 'rectangle', angle: 0, strokeColor: '#1e1e1e',
	backgroundColor: '#a5d8ff', fillStyle: 'solid', strokeWidth: 2, strokeStyle: 'solid', roughness: 1,
	opacity: 100, groupIds: [], frameId: null, roundness: null, seed: 1, version: 1, versionNonce: x + 1,
	isDeleted: false, boundElements: null, updated: 1, link: null, locked: false, index: 'a0'
});

export async function exportAs(page: Page, format: 'PNG' | 'SVG'): Promise<Buffer> {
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
export const corner = (page: Page, png: Buffer) =>
	page.evaluate(async (url) => {
		const image = new Image();
		image.src = url;
		await image.decode();
		const context = new OffscreenCanvas(1, 1).getContext('2d')!;
		context.drawImage(image, 0, 0);
		return Array.from(context.getImageData(0, 0, 1, 1).data);
	}, `data:image/png;base64,${png.toString('base64')}`);
