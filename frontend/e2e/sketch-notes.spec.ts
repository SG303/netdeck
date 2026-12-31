import { expect, type Page } from '@playwright/test';

import { BASE, Server } from './server';
import { canvas, draw, entryOf, HEADERS, list, seed, test } from './sketch';

const DESK = `${BASE}/api/m/desk`;

interface Note {
	id: string;
	title: string;
	body: string;
	revision: number;
}

const server = new Server();
test.beforeAll(() => server.start());
test.afterAll(() => server.close());

async function createNote(page: Page, fields: Record<string, unknown>): Promise<Note> {
	const response = await page.request.post(`${DESK}/entries`, { headers: HEADERS, data: fields });
	expect(response.status()).toBe(201);
	return (await response.json()) as Note;
}

const bodyOf = async (page: Page, id: string) =>
	((await (await page.request.get(`${DESK}/entries/${id}`)).json()) as Note).body;

const text = (page: Page) => page.getByRole('textbox', { name: 'Notiz' });
const embed = (page: Page) => page.getByRole('button', { name: /^Skizze öffnen/ });
const over = (page: Page) => page.locator('.over');
const back = (page: Page) => page.getByRole('button', { name: /^Zurück zur (Notiz|Tagesnotiz)$/ });
const REF = /\]\(sketch:([0-9a-f-]{36})\)/;

async function menu(page: Page, item: string) {
	await page.getByRole('button', { name: 'Skizze einfügen' }).click();
	await page.getByRole('menuitem', { name: item }).click();
}

test('draws a sketch from a note, shows its current state and names the note', async ({ page }) => {
	const note = await createNote(page, { title: 'Umbau Nord', customer: 'Beispiel AG', body: 'Erste Zeile\n\nLetzte Zeile' });
	await page.goto(`/m/desk/note/${note.id}`);
	await text(page).getByText('Erste Zeile').click();
	await menu(page, 'Neu zeichnen');
	await expect(canvas(page)).toBeVisible();
	await expect(over(page).getByLabel('Kunde')).toHaveValue('Beispiel AG');
	await draw(page);
	await over(page).getByLabel('Titel').fill('Core [neu]');
	await back(page).click();
	await expect(over(page)).toBeHidden();
	await expect(page).toHaveURL(new RegExp(`${note.id}$`));

	// At the cursor, on lines of its own, with the text around it unchanged.
	await expect.poll(() => bodyOf(page, note.id)).toMatch(/^Erste Zeile\n\n!\[.+\]\(sketch:[0-9a-f-]{36}\)\n\nLetzte Zeile$/);
	const sketch = REF.exec(await bodyOf(page, note.id))![1];
	await expect(embed(page)).toHaveAccessibleName('Skizze öffnen: Core [neu]');
	const picture = embed(page).locator('img');
	await expect.poll(() => picture.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(50);

	// A change shows up without a change of the note.
	const before = await picture.getAttribute('src');
	const body = await bodyOf(page, note.id);
	await embed(page).click();
	await expect(canvas(page)).toBeVisible();
	await draw(page, 150, 120);
	await back(page).click();
	await expect(picture).not.toHaveAttribute('src', before!);
	expect((await entryOf(page, sketch)).scene.elements).toHaveLength(2);
	expect(await bodyOf(page, note.id)).toBe(body);

	await page.goto(`/m/sketch/${sketch}`);
	await page.getByRole('button', { name: 'Notizen mit dieser Skizze' }).click();
	await page.getByRole('menuitem', { name: 'Umbau Nord' }).click();
	await expect(embed(page)).toBeVisible();

	// Deleting names the note, which then says what happened.
	await page.goto(`/m/sketch/${sketch}`);
	await page.getByRole('button', { name: 'Weitere Aktionen' }).click();
	await page.getByRole('menuitem', { name: 'Löschen' }).click();
	const dialog = page.getByRole('dialog');
	await expect(dialog.getByRole('listitem')).toHaveText('Umbau Nord');
	await dialog.getByRole('button', { name: 'Löschen' }).click();
	await expect(page).toHaveURL(/\/m\/sketch$/);
	await page.goto(`/m/desk/note/${note.id}`);
	await expect(text(page).getByText('Skizze gelöscht')).toBeVisible();
});

test('nothing drawn leaves the note alone; the browser goes back to the note', async ({ page }) => {
	const note = await createNote(page, { title: 'Leer', body: 'Text' });
	const before = (await list(page)).length;
	await page.goto('/m/desk/notes');
	await page.getByRole('row', { name: 'Leer' }).click();
	await menu(page, 'Neu zeichnen');
	await expect(canvas(page)).toBeVisible();
	await back(page).click();
	await expect(over(page)).toBeHidden();
	expect(await bodyOf(page, note.id)).toBe('Text');
	expect(await list(page)).toHaveLength(before);

	await menu(page, 'Neu zeichnen');
	await expect(canvas(page)).toBeVisible();
	await draw(page);
	await page.goBack();
	await expect(over(page)).toBeHidden();
	await expect(page).toHaveURL(new RegExp(note.id));
	// An untouched note gets the sketch at its end.
	await expect.poll(() => bodyOf(page, note.id)).toMatch(/^Text\n\n!\[.+\]\(sketch:.+\)\n$/);

	// Leaving by a shortcut right after a change stores it too.
	await embed(page).click();
	await expect(canvas(page)).toBeVisible();
	await draw(page, 150, 120);
	await page.keyboard.press('Alt+n');
	await expect(page).toHaveURL(/note\/new$/);
	await expect(over(page)).toBeHidden();
	const sketch = REF.exec(await bodyOf(page, note.id))![1];
	expect((await entryOf(page, sketch)).scene.elements).toHaveLength(2);
});

test('a new note, a task note and the empty daily note take sketches', async ({ page }) => {
	const sketch = await seed(page, 'Verkabelung Etage 3');
	await page.goto('/m/desk/note/new');
	await menu(page, 'Neu zeichnen');
	await expect(canvas(page)).toBeVisible();
	await draw(page);
	// The note gets its address while the sketch is still open.
	await expect(page).toHaveURL(/note\/[0-9a-f-]{36}$/);
	await expect(canvas(page)).toBeVisible();
	await draw(page, 150, 120);
	await back(page).click();
	await expect(embed(page)).toBeVisible();

	const task = await createNote(page, { kind: 'task', title: 'Prüfen', body: '' });
	await page.goto(`/m/desk/note/${task.id}`);
	await text(page).click();
	await page.keyboard.type('Siehe [[Verkabel');
	const choice = page.locator('.cm-tooltip-autocomplete li', { hasText: 'Verkabelung Etage 3' });
	await expect(choice).toContainText('Skizze');
	await choice.click();
	await expect.poll(() => bodyOf(page, task.id)).toBe(`Siehe ![Verkabelung Etage 3](sketch:${sketch.id})`);

	await page.goto('/m/desk?focus=daily');
	await menu(page, 'Bestehende wählen');
	const dialog = page.getByRole('dialog', { name: 'Skizze einfügen' });
	await dialog.getByLabel('Skizzen durchsuchen').fill('etage 3');
	await expect(dialog.getByRole('listitem')).toHaveCount(1);
	await dialog.getByRole('listitem').getByRole('button').click();
	await expect(embed(page)).toBeVisible();
	const notes = async () =>
		((await (await page.request.get(`${DESK}/sketches/${sketch.id}/notes`)).json()) as { kind: string }[]).map((n) => n.kind);
	await expect.poll(notes).toEqual(['daily', 'task']);
	// On top of the whole page, not inside the narrow column of the daily note.
	await embed(page).click();
	await expect(canvas(page)).toBeVisible();
	expect((await over(page).boundingBox())!.width).toBeGreaterThan(900);
	await expect(back(page)).toHaveText('Zurück zur Tagesnotiz');
	await back(page).click();
	await expect(over(page)).toBeHidden();
});

test('an open note follows a change from another window; the export names left out sketches', async ({ page, context }) => {
	const sketch = await seed(page, 'Fernwartung');
	const note = await createNote(page, { title: 'Zwei Fenster', body: `![Fernwartung](sketch:${sketch.id})\n` });
	await page.goto(`/m/desk/note/${note.id}`);
	await expect(embed(page)).toHaveAccessibleName('Skizze öffnen: Fernwartung');
	const other = await context.newPage();
	await other.goto(`/m/sketch/${sketch.id}`);
	await expect(canvas(other)).toBeVisible();
	await other.getByLabel('Titel').fill('Fernwartung neu');
	await expect(embed(page)).toHaveAccessibleName('Skizze öffnen: Fernwartung neu');
	await expect(embed(page).locator('img')).toBeVisible();

	await page.goto('/settings');
	await page.getByRole('button', { name: 'Exportieren', exact: true }).click();
	await expect(page.getByRole('dialog')).toContainText('nicht enthalten. Im ZIP bleiben nur die Links dazu.');
});
