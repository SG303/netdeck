import { expect, type Page } from '@playwright/test';

import { BASE, Server } from './server';
import { canvas, draw, entryOf, HEADERS, openSketch, saved, test, write } from './sketch';

const server = new Server();
test.beforeAll(() => server.start());
test.afterAll(() => server.close());

interface Read {
	id: string;
	revision: number;
	devices: { id: string; text: string; shape: string; x: number; y: number; width: number; height: number }[];
	links: { id: string; from: string | null; to: string | null; text: string; arrow: string }[];
	texts: { text: string }[];
}
interface Answer {
	isError?: boolean;
	content: { type: string; text?: string; mimeType?: string; data?: string }[];
}

let key = '';

/** Calls a tool the way an agent does: over /mcp with the key and without an Origin. */
async function raw(page: Page, name: string, args: Record<string, unknown>): Promise<Answer> {
	if (!key) {
		const on = await page.request.put(`${BASE}/api/system/agent`, { headers: HEADERS, data: { enabled: true } });
		key = ((await on.json()) as { key: string }).key;
		await page.request.put(`${BASE}/api/system/agent/write`, { headers: HEADERS, data: { write: true } });
	}
	const response = await page.request.post(`${BASE}/mcp`, {
		headers: { Authorization: `Bearer ${key}`, Accept: 'application/json, text/event-stream' },
		data: { jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name, arguments: args } }
	});
	return ((await response.json()) as { result: Answer }).result;
}

async function tool(page: Page, name: string, args: Record<string, unknown>): Promise<Read> {
	const answer = await raw(page, name, args);
	expect(answer.isError, answer.content[0].text).toBeFalsy();
	return JSON.parse(answer.content[0].text!) as Read;
}

const topology = {
	devices: [
		{ id: 'wan', text: 'Internet', shape: 'ellipse', color: 'gray' },
		{ id: 'fw1', text: 'Firewall 1\naktiv', color: 'red' },
		{ id: 'fw2', text: 'Firewall 2\nstandby', color: 'red' },
		{ id: 'core', text: 'Core-Switch\n192.0.2.1', color: 'blue' }
	],
	links: [
		{ from: 'wan', to: 'fw1' },
		{ from: 'wan', to: 'fw2' },
		{ from: 'fw1', to: 'fw2', text: 'HA', style: 'dashed' },
		{ from: 'fw1', to: 'core', text: 'LACP' },
		{ from: 'fw2', to: 'core', text: 'LACP' }
	]
};

const pairs = (sketch: Read) => sketch.links.map((l) => [l.from, l.to].sort().join('-')).sort();

/** Where a point of the drawing is on the screen; the sheet opens without a zoom. */
async function onScreen(page: Page, sketch: Read, x: number, y: number) {
	const box = (await canvas(page).boundingBox())!;
	const left = Math.min(...sketch.devices.map((d) => d.x));
	const right = Math.max(...sketch.devices.map((d) => d.x + d.width));
	const top = Math.min(...sketch.devices.map((d) => d.y));
	const bottom = Math.max(...sketch.devices.map((d) => d.y + d.height));
	return { x: box.x + box.width / 2 + x - (left + right) / 2, y: box.y + box.height / 2 + y - (top + bottom) / 2 };
}

test('a sketch by an agent gets its picture, opens unchanged and can be drawn on', async ({ page, saves }) => {
	const sketch = await tool(page, 'sketch_create', { title: 'Vom Agent', ...topology });
	const direct = await raw(page, 'sketch_image', { sketch_id: sketch.id });
	expect(direct.isError, direct.content[0].text).toBeFalsy();
	expect(direct.content[0]).toMatchObject({ type: 'image', mimeType: 'image/png' });
	expect(Buffer.from(direct.content[0].data!, 'base64').subarray(0, 8).toString('hex')).toBe('89504e470d0a1a0a');

	await page.goto('/m/sketch');
	const picture = page.getByRole('link', { name: 'Vom Agent' }).locator('img');
	await expect(picture).toBeVisible();
	await expect.poll(() => picture.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(300);
	const shown = await raw(page, 'sketch_image', { sketch_id: sketch.id });
	expect(shown.content[0]).toMatchObject({ type: 'image', mimeType: 'image/png' });
	expect(saves).toEqual([]);

	// Looking at it changes nothing, and Excalidraw accepts every element as it is.
	const before = await entryOf(page, sketch.id);
	await openSketch(page, sketch.id);
	await page.waitForTimeout(1500);
	expect(await entryOf(page, sketch.id)).toEqual(before);

	// The links are real ones: they follow a device that is moved by hand.
	const core = sketch.devices.find((d) => d.id === 'core')!;
	const grip = await onScreen(page, sketch, core.x + 12, core.y + core.height / 2);
	await page.mouse.move(grip.x, grip.y);
	await page.mouse.down();
	await page.mouse.move(grip.x + 150, grip.y + 30, { steps: 8 });
	await page.mouse.up();
	await expect.poll(async () => (await entryOf(page, sketch.id)).revision).toBeGreaterThan(1);
	await saved(page);
	const moved = await tool(page, 'sketch_get', { sketch_id: sketch.id });
	expect(moved.devices.find((d) => d.id === 'core')!.x).toBeGreaterThan(core.x + 100);
	expect(pairs(moved)).toEqual(pairs(sketch));
	const ends = async () => {
		const { elements } = (await entryOf(page, sketch.id)).scene as unknown as {
			elements: { id: string; x: number; y: number; points: [number, number][] }[];
		};
		return moved.links.filter((l) => l.text === 'LACP').map((l) => {
			const line = elements.find((e) => e.id === l.id)!;
			return line.y + line.points.at(-1)![1];
		});
	};
	for (const y of await ends()) expect(Math.abs(y - (core.y + 30))).toBeLessThan(40);
});

test('an agent reads what was drawn by hand and extends it in the open window', async ({ page }) => {
	await openSketch(page);
	await page.getByLabel('Titel').fill('Von Hand');
	await draw(page, -200, -60);
	await draw(page, 120, -60);
	const box = (await canvas(page).boundingBox())!;
	const middle = { x: box.x + box.width / 2, y: box.y + box.height / 2 };
	await page.keyboard.press('5');
	await page.mouse.move(middle.x - 105, middle.y - 35);
	await page.mouse.down();
	await page.mouse.move(middle.x + 115, middle.y - 35, { steps: 6 });
	await page.mouse.up();
	// A name typed into a shape, and a loose text on top of the other one.
	await page.keyboard.press('Escape');
	await page.mouse.dblclick(middle.x - 155, middle.y - 35);
	await page.keyboard.type('Proxy');
	await page.keyboard.press('Escape');
	await page.keyboard.press('Escape');
	await write(page, 'Mail', 140, -48);
	await expect(page).toHaveURL(/\/m\/sketch\/[0-9a-f-]{36}$/);
	const id = page.url().split('/').pop()!;
	await expect.poll(async () => (await entryOf(page, id)).scene.elements.length).toBe(5);
	await saved(page);

	const read = await tool(page, 'sketch_get', { sketch_id: id });
	expect(read.devices.map((d) => d.text).sort()).toEqual(['Mail', 'Proxy']);
	expect(read.links).toHaveLength(1);
	const names = Object.fromEntries(read.devices.map((d) => [d.id, d.text]));
	expect([names[read.links[0].from!], names[read.links[0].to!], read.links[0].arrow]).toEqual(['Proxy', 'Mail', 'to']);

	const mail = read.devices.find((d) => d.text === 'Mail')!;
	const more = await tool(page, 'sketch_change', {
		sketch_id: id,
		revision: read.revision,
		add_devices: [{ id: 'db', text: 'Datenbank', color: 'green' }],
		add_links: [{ from: mail.id, to: 'db' }]
	});
	const place = (sketch: Read) =>
		sketch.devices.filter((d) => d.id !== 'db').map(({ id, x, y, width, height }) => ({ id, x, y, width, height }));
	expect(place(more)).toEqual(place(read));

	// The open window shows it: the next change by hand keeps the device of the agent.
	await expect(page.getByRole('button', { name: 'Neue Version laden' })).toBeHidden();
	await page.waitForTimeout(700);
	await draw(page, -250, 150);
	await expect.poll(async () => (await tool(page, 'sketch_get', { sketch_id: id })).devices.length).toBe(4);
	const after = await tool(page, 'sketch_get', { sketch_id: id });
	expect(after.devices.map((d) => d.text)).toContain('Datenbank');
	expect(place(after).slice(0, 2)).toEqual(place(read));

	// One click takes the agent's change back.
	await page.getByRole('button', { name: 'Ältere Stände' }).click();
	const item = page.getByRole('listitem').filter({ hasText: 'vor einer Agent-Änderung' });
	await item.getByRole('button', { name: 'Wiederherstellen' }).click();
	await expect.poll(async () => (await tool(page, 'sketch_get', { sketch_id: id })).devices.length).toBe(2);
});

test('a note shows the sketch an agent put into it', async ({ page }) => {
	const sketch = await tool(page, 'sketch_create', { title: 'Für die Notiz', ...topology });
	const note = await tool(page, 'desk_create', { title: 'Mit Skizze', body: `![Plan](sketch:${sketch.id})\n` });
	await page.goto(`/m/desk/note/${note.id}`);
	const picture = page.getByRole('button', { name: 'Skizze öffnen: Für die Notiz' }).locator('img');
	await expect.poll(() => picture.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(300);
	const before = await picture.getAttribute('src');
	await tool(page, 'sketch_change', { sketch_id: sketch.id, revision: 1, update: [{ id: 'core', text: 'Neuer Core' }] });
	await expect(picture).not.toHaveAttribute('src', before!);
	await expect(picture).toBeVisible();
});
