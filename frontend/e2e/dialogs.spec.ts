import { expect, test, type Page } from '@playwright/test';
import { BASE, Server } from './server';

// A question of netdeck does not stop the page like one of the browser. The answer
// must only ever apply to what the question was about.
const server = new Server();
test.beforeAll(async () => server.start());
test.afterAll(async () => server.close());

const headers = { Origin: BASE };
async function call<T>(page: Page, method: string, path: string, data?: unknown): Promise<T> {
	const response = await page.request.fetch(BASE + path, { method, headers, data });
	expect(response.ok(), await response.text()).toBe(true);
	return (await response.json()) as T;
}

const time = '2026-01-10T08:00:00Z';
const capture = (raw: string) => ({ raw, time, accepted: true });
const device = (name: string, captures: object[] = []) => ({ name, after: false, stage: '1', captures });
interface Saved { id: number; revision: number; status: string; plan: { switches: { name: string }[] } }

const migration = (page: Page, switches: object[]) =>
	call<Saved>(page, 'POST', '/api/m/mac/plans', { name: 'Umbau', active: ['1'], switches });

test('a question is gone with the page it belongs to', async ({ page }) => {
	const { id } = await migration(page, [device('SW-A', [capture('10 0011.2233.4401 dynamic Gi1')])]);
	await page.goto('/m/mac?plan=list');
	await page.getByRole('link', { name: /Umbau/ }).click();
	await page.getByText('Abschliessen', { exact: true }).click();
	const question = page.getByRole('dialog', { name: 'Migration abschliessen?' });
	await expect(question).toBeVisible();
	await page.keyboard.press('Alt+1'); // a shortcut does not lead away below the question
	await expect(page).toHaveURL(/plan=\d+/);
	await expect(question).toBeVisible();
	await page.goBack();
	await expect(page).toHaveURL(/plan=list/);
	await expect(question).toHaveCount(0);
	expect((await call<Saved>(page, 'GET', `/api/m/mac/plans/${id}`)).status).toBe('active');
});

test('a switch is only removed from the migration the question was about', async ({ page }) => {
	const old = [device('SW-A', [capture('10 0011.2233.4401 dynamic Gi1')]), device('SW-Leer')];
	const { id, revision } = await migration(page, old);
	await page.goto(`/m/mac?plan=${id}`);
	await page.getByRole('row', { name: /SW-Leer/ }).getByText('Entfernen').click();
	const question = page.getByRole('dialog', { name: 'Switch entfernen?' });
	await expect(question).toContainText('SW-Leer');
	// Another window puts a switch in front: the same place now holds SW-A.
	const plan = (await call<Saved>(page, 'GET', `/api/m/mac/plans/${id}`)).plan;
	await call(page, 'PUT', `/api/m/mac/plans/${id}?revision=${revision}`, { ...plan, switches: [device('SW-Neu'), ...plan.switches] });
	await question.getByRole('button', { name: 'Entfernen' }).click();
	await expect(page.getByRole('alert')).toContainText('Migration wurde geändert');
	const after = await call<Saved>(page, 'GET', `/api/m/mac/plans/${id}`);
	expect(after.plan.switches.map((s) => s.name)).toEqual(['SW-Neu', 'SW-A', 'SW-Leer']);
});

test('going back to another ping session closes the question', async ({ page }) => {
	const create = (name: string) => call<{ id: number }>(page, 'POST', '/api/m/ping/sessions', { name, format: 'paste', content: '127.0.0.1 a' });
	const [first, second] = [await create('Sitzung Eins'), await create('Sitzung Zwei')];
	await page.goto(`/m/ping/${first.id}`);
	await page.locator('.side').getByRole('link', { name: /Sitzung Zwei/ }).click();
	await expect(page.locator('.hdr')).toContainText('Sitzung Zwei');
	await page.getByRole('button', { name: /Abschliessen, Link/ }).click();
	await page.getByRole('menuitem', { name: 'Löschen…' }).click();
	const question = page.getByRole('dialog', { name: 'Sitzung löschen?' });
	await expect(question).toContainText('Sitzung Zwei');
	await page.goBack();
	await expect(page.locator('.hdr')).toContainText('Sitzung Eins');
	await expect(question).toHaveCount(0);
	expect(second.id).not.toBe(first.id);

	// A closed session gets no more events: it has to load on its own.
	await call(page, 'POST', `/api/m/ping/sessions/${first.id}/close`, {});
	await page.locator('.side').getByRole('link', { name: /Sitzung Zwei/ }).click();
	await expect(page.locator('.hdr')).toContainText('Sitzung Zwei');
	await page.goBack();
	await expect(page.locator('.hdr')).toContainText('Sitzung Eins');
	await expect(page.getByText('Abgeschlossen am')).toBeVisible();
});

test('a note or sketch changed elsewhere is not deleted with the old question', async ({ page }) => {
	const note = await call<{ id: string; revision: number }>(page, 'POST', '/api/m/desk/entries', { title: 'Notiz', body: 'alt', client: 'x' });
	await page.goto(`/m/desk/note/${note.id}`);
	await page.locator('.hdr [aria-haspopup=menu]').last().click();
	await page.getByRole('menuitem', { name: 'Löschen' }).click();
	const question = page.getByRole('dialog', { name: 'Notiz löschen?' });
	await expect(question).toBeVisible();
	await call(page, 'PUT', `/api/m/desk/entries/${note.id}`, { title: 'Notiz', body: 'neu', revision: note.revision, client: 'other' });
	await expect(question).toHaveCount(0);
	await expect(page.getByText('Die Notiz wurde gerade anderswo geändert.')).toBeVisible();

	const id = '00000000-0000-4000-8000-000000000001';
	const box = { id: 'a', type: 'rectangle', x: 0, y: 0, width: 100, height: 60, version: 1, versionNonce: 1, isDeleted: false };
	const sketch = await call<{ revision: number }>(page, 'POST', '/api/m/sketch/entries', { id, title: 'Skizze', elements: [box], client: 'x' });
	await page.goto(`/m/sketch/${id}`);
	await expect(page.locator('.excalidraw canvas').first()).toBeVisible();
	await page.getByRole('button', { name: 'Weitere Aktionen' }).click();
	await page.getByRole('menuitem', { name: 'Löschen' }).click();
	const other = page.getByRole('dialog', { name: 'Skizze löschen?' });
	await expect(other).toBeVisible();
	await call(page, 'PUT', `/api/m/sketch/entries/${id}`, { title: 'Skizze neu', elements: [box], revision: sketch.revision, client: 'other' });
	await expect(other).toHaveCount(0);
	await expect(page.getByLabel('Titel')).toHaveValue('Skizze neu');
});
