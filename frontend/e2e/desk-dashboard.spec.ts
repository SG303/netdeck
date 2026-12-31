import { expect, type Page } from '@playwright/test';
import { API, create, HEADERS, saved, setVim, test } from './desk';
import { Server } from './server';

const server = new Server();
test.beforeAll(async () => server.start());
test.afterAll(async () => server.close());

test('quick capture, focus while editing, date navigation and clearing', async ({ page }) => {
	await page.goto('/');
	await page.getByRole('heading', { name: 'Desk' }).waitFor();
	await page.keyboard.press('Alt+q');
	const journal = page.getByRole('textbox', { name: 'Tagesnotiz' });
	await expect(journal).toBeFocused();
	await page.keyboard.insertText('09:15 Uplink\n- [ ] Messen ⭐');
	await saved(page);
	await expect(page.locator('.cm-time')).toHaveText('09:15');
	await page.keyboard.press('End');
	await page.keyboard.insertText('\nMesswerte');
	await page.getByRole('checkbox', { name: 'Erledigt: Messen' }).click();
	await page.getByRole('link', { name: 'Vorheriger Tag' }).click();
	await expect(journal).not.toContainText('Messwerte');
	await page.keyboard.press('Alt+q');
	await expect(journal).toBeFocused();
	await expect(journal).toContainText('Messwerte');
	await page.reload();
	await expect(journal).toContainText('Messwerte');
	await expect(page.getByRole('checkbox', { name: 'Erledigt: Messen' })).toHaveCount(0);
	const url = API + '/entries?kind=daily';
	const result = await page.request.get(url);
	expect(await result.json()).toMatchObject({ items: [{ kind: 'daily' }] });
	const stored = await page.request.get(API + '/daily/' + new URL(page.url()).searchParams.get('day'));
	expect(await stored.json()).toMatchObject({ body: '09:15 Uplink\n- [x] Messen ⭐\nMesswerte' });
	await journal.focus();
	await page.keyboard.press('Control+a');
	await page.keyboard.press('Backspace');
	await saved(page);
	expect(await (await page.request.get(url)).json()).toMatchObject({ items: [] });
});

test('dashboard shows progress, persists folding and opens from Vim', async ({ page }) => {
	const project = await create(page, { title: 'Wechsel', project: true, body: '## Test\n- [x] A\n- [ ] B' });
	await setVim(page, true);
	await page.goto(`/m/desk/note/${project.id}`);
	await page.locator('.cm-content').focus();
	await page.keyboard.press('Alt+q');
	await expect(page.getByRole('textbox', { name: 'Tagesnotiz' })).toBeFocused();
	const section = page.getByRole('button', { name: 'Aktive Projekte' });
	await expect(page.locator('a.project')).toContainText('1 / 2');
	await section.click();
	await page.reload();
	await expect(section).toHaveAttribute('aria-expanded', 'false');
	await setVim(page, false);
});

test('the first daily save reaches another tab and conflicts preserve local edits', async ({ page, context }) => {
	const other = await context.newPage();
	try {
		const address = '/m/desk?day=2026-10-08';
		await page.goto(address);
		await other.goto(address);
		const journal = other.getByRole('textbox', { name: 'Tagesnotiz' });
		await journal.waitFor();
		await page.locator('.cm-content').focus();
		await page.keyboard.insertText('First');
		await expect(journal).toContainText('First');
		await journal.focus();
		await other.keyboard.insertText('Local');
		const url = API + '/daily/2026-10-08';
		const current = await (await page.request.get(url)).json() as { id: string; revision: number };
		const response = await page.request.put(url, {
			headers: HEADERS,
			data: { id: current.id, revision: current.revision, body: 'Remote' }
		});
		expect(response.ok()).toBe(true);
		await expect(other.getByRole('alert')).toContainText('anderswo geändert');
		await expect(journal).toContainText('Local');
		await other.getByRole('button', { name: 'Neu laden' }).click();
		await expect(journal).toHaveText('Remote');
	} finally {
		await other.close();
	}
});

test('Alt+Z inserts and updates local time in all Desk editors', async ({ page }) => {
	await page.clock.setFixedTime(new Date(2026, 11, 17, 9, 5));
	await page.goto('/m/desk?day=2026-12-17');
	const editor = page.locator('.cm-content');
	await editor.focus();
	await page.keyboard.press('Alt+z');
	await page.keyboard.insertText('Übergabe');
	await expect(editor).toHaveText('09:05 Übergabe');
	await expect(editor.locator('.cm-time')).toHaveText('09:05');
	await page.clock.setFixedTime(new Date(2026, 11, 17, 14, 32));
	await page.keyboard.press('Alt+z');
	await expect(editor).toHaveText('14:32 Übergabe');
	await saved(page);

	for (const kind of ['note', 'task']) {
		await setVim(page, kind === 'task');
		const entry = await create(page, { kind, title: 'Zeit', body: 'Anruf' });
		await page.goto(`/m/desk/note/${entry.id}`);
		await editor.focus();
		await page.keyboard.press('Control+Alt+z');
		await expect(editor).toHaveText('Anruf');
		await page.keyboard.press('Alt+z');
		await expect(editor).toHaveText('14:32 Anruf');
		await expect(editor.locator('.cm-time')).toHaveCount(0);
		await saved(page);
	}
	await setVim(page, false);
});

test('Alt+Z on a task keeps it in Tasks and in the focus', async ({ page }) => {
	await page.goto('/m/desk?day=2026-10-20');
	const journal = page.getByRole('textbox', { name: 'Tagesnotiz' });
	await journal.focus();
	await page.keyboard.insertText('- [ ] Ersatzmodul bestellen ⭐');
	await page.keyboard.press('Alt+z');
	await page.keyboard.press('Alt+z');
	await saved(page);
	const stored = async () => ((await (await page.request.get(`${API}/daily/2026-10-20`)).json()) as { body: string }).body;
	expect(await stored()).toMatch(/^- \[ \] \d\d:\d\d Ersatzmodul bestellen ⭐$/);
	await page.reload();
	await expect(page.locator('.rail').getByText(/^\d\d:\d\d Ersatzmodul bestellen$/)).toHaveCount(1);
});

test('a finished plan still shows open tasks in related notes', async ({ page }) => {
	const project = await create(page, { title: 'Switchwechsel', project: true, body: '# Umbau\n- [x] Uplinks' });
	await create(page, { title: 'Abnahme', in_project: project.id, body: '- [ ] Messen\n- [ ] Protokoll' });
	await page.goto('/m/desk');
	await expect(page.locator('a.project', { hasText: 'Switchwechsel' })).toContainText('Plan 1 / 1');
	await page.getByRole('link', { name: '2 offen in zugehörigen Notizen' }).click();
	await expect(page).toHaveURL(new RegExp(`sel=entry:${project.id}`));
	await expect(page.locator('.main .task')).toHaveCount(2);
});

test('back from a note restores the search and focuses the opened hit', async ({ page }) => {
	const hit = await create(page, { title: 'Standort Süd', customer: 'Kunde S', body: 'Switch 192.0.2.17' });
	await create(page, { title: 'Standort Süd 2', customer: 'Kunde T', body: 'Switch 192.0.2.17' });
	const search = page.getByRole('textbox', { name: 'Notizen durchsuchen' });
	const rows = page.locator('a.row');
	const back = [() => page.goBack(), () => page.getByRole('button', { name: 'Zurück zu Notizen' }).click()];
	await page.goto('/m/desk/notes');
	await search.fill('192.0.2.17');
	await page.getByLabel('Kunde', { exact: true }).selectOption('Kunde S');
	await expect(rows).toHaveCount(1);
	for (const leave of back) {
		await rows.first().click();
		await expect(page).toHaveURL(new RegExp(`/m/desk/note/${hit.id}`));
		await expect(page.locator('.cm-content')).toContainText('192.0.2.17');
		await leave();
		await expect(search).toHaveValue('192.0.2.17');
		await expect(rows).toHaveCount(1);
		await expect(rows.first()).toBeFocused();
	}
	await page.getByRole('button', { name: 'Suche leeren' }).click();
	await expect(search).toHaveValue('');
});

test('the right column lists all tasks and works with the open daily note', async ({ page }) => {
	const note = await create(page, { title: 'Standort', customer: 'Beispiel AG', body: '- [ ] Patchen' });
	await create(page, { kind: 'task', title: 'Rückruf', customer: 'Testkunde' });
	await page.goto('/m/desk');
	const journal = page.getByRole('textbox', { name: 'Tagesnotiz' });
	const rail = page.locator('.rail');
	const row = (text: string) => rail.getByRole('button', { name: text, exact: true });
	await expect(rail.getByRole('button', { name: /^Fällig/ })).toBeVisible();
	await rail.getByRole('button', { name: /^Alle Tasks/ }).click();
	await expect(rail.getByRole('button', { name: /^Fällig/ })).toHaveCount(0);
	await expect(page.getByRole('complementary', { name: 'Auswahl' })).toHaveCount(0);
	await expect(row('Patchen')).toBeVisible();

	// Tick, star and promote lines of the open note while it has unsaved text.
	await journal.focus();
	await page.keyboard.insertText('- [ ] Tagestask\n- [ ] Anruf');
	await saved(page);
	await expect(row('Tagestask')).toBeVisible();
	await page.keyboard.press('Control+End');
	await page.keyboard.insertText('\nNoch nicht gespeichert');
	await rail.getByRole('checkbox', { name: 'Erledigt: Tagestask' }).click();
	await expect(row('Tagestask')).toHaveCount(0);
	await expect(journal.getByRole('checkbox').first()).toBeChecked();
	await expect(journal).toContainText('Noch nicht gespeichert');
	await rail.getByRole('button', { name: 'Weitere Aktionen: Anruf' }).click();
	await page.getByRole('menuitem', { name: 'Als Task-Notiz anlegen' }).click();
	const day = new Date();
	const iso = [day.getFullYear(), day.getMonth() + 1, day.getDate()].map((n) => String(n).padStart(2, '0')).join('-');
	const body = async () => ((await (await page.request.get(`${API}/daily/${iso}`)).json()) as { body: string }).body;
	await expect.poll(body).toMatch(/^- \[x\] Tagestask\n.*\[Anruf\]\(desk:.*\)\nNoch nicht gespeichert$/);
	await journal.focus();
	await page.keyboard.press('Control+End');
	await page.keyboard.insertText('\n- [ ] Danach');
	await saved(page);
	await expect.poll(body).toMatch(/\[Anruf\]\(desk:.*\)\nNoch nicht gespeichert\n- \[ \] Danach$/);
	await expect(page.getByRole('alert')).toHaveCount(0);

	// A task of the open note jumps to its line, other tasks open their note.
	await row('Danach').click();
	await expect(journal).toBeFocused();
	await expect(page.locator('.cm-flash')).toContainText('Danach');
	// The menu keeps all customers, so one filter changes directly to another.
	const customer = rail.getByLabel('Kunde', { exact: true });
	await customer.selectOption('Testkunde');
	await expect(row('Patchen')).toHaveCount(0);
	await customer.selectOption('Beispiel AG');
	await expect(row('Rückruf')).toHaveCount(0);
	await row('Patchen').click();
	await expect(page).toHaveURL(new RegExp(`/m/desk/note/${note.id}`));
	await page.getByRole('button', { name: 'Zurück zu Tasks' }).click();
	await expect(customer).toHaveValue('Beispiel AG'); // the tab and its filters are remembered
	await expect(row('Patchen')).toBeVisible();
	await expect(row('Rückruf')).toHaveCount(0);
	await customer.selectOption('');
	await expect(row('Rückruf')).toBeVisible();
	await rail.getByRole('button', { name: 'Übersicht' }).click();
	await expect(rail.getByRole('button', { name: /^Fällig/ })).toBeVisible();
});

test('the right column resizes by dragging and keyboard, persists and resets', async ({ page }) => {
	await page.setViewportSize({ width: 1440, height: 900 });
	await page.goto('/m/desk');
	const rail = page.locator('.rail');
	const width = async () => (await rail.boundingBox())!.width;
	const grip = page.getByRole('separator', { name: 'Breite des rechten Bereichs' });
	const initial = await width();
	const drag = async (offset: number) => {
		const box = (await grip.boundingBox())!;
		await page.mouse.move(box.x, 400);
		await page.mouse.down();
		await page.mouse.move(box.x + offset, 400, { steps: 4 });
		await page.mouse.up();
	};
	await drag(-120);
	expect(Math.abs((await width()) - initial - 120)).toBeLessThan(4);
	const wide = await width();
	await page.reload();
	await grip.waitFor();
	expect(Math.abs((await width()) - wide)).toBeLessThan(1);
	await drag(1000);
	expect(Math.abs((await width()) - 280)).toBeLessThan(2);
	await grip.focus();
	await page.keyboard.press('ArrowLeft');
	expect(await width()).toBeGreaterThan(295);
	await grip.dblclick();
	expect(Math.abs((await width()) - initial)).toBeLessThan(1);
});

test('the notes list filters by customer and kind', async ({ page }) => {
	await create(page, { title: 'Filter A', customer: 'Kunde A' });
	await create(page, { kind: 'task', title: 'Filter B', customer: 'Kunde A' });
	await create(page, { title: 'Filter C', customer: 'Kunde C' });
	await page.goto('/m/desk/notes');
	const row = (text: string) => page.getByRole('row').filter({ hasText: text });
	await expect(row('Filter C')).toBeVisible();
	await page.getByLabel('Kunde', { exact: true }).selectOption('Kunde A');
	await expect(row('Filter C')).toHaveCount(0);
	await expect(row('Filter B')).toBeVisible();
	await page.getByLabel('Status', { exact: true }).selectOption('active');
	await expect(row('Filter B')).toHaveCount(0);
	await page.getByLabel('Art', { exact: true }).selectOption('task'); // resets the status
	await expect(row('Filter B')).toBeVisible();
	await expect(row('Filter A')).toHaveCount(0);
});

test('typing while the task list changes the daily note keeps both changes', async ({ page }) => {
	await page.goto('/m/desk?day=2026-10-09');
	const journal = page.getByRole('textbox', { name: 'Tagesnotiz' });
	await journal.focus();
	await page.keyboard.insertText('- [ ] Kabel');
	await saved(page);
	const rail = page.locator('.rail');
	await rail.getByRole('button', { name: /^Alle Tasks/ }).click();
	// Hold the answer back until the editor has new text.
	let release = () => {};
	const held = new Promise<void>((ok) => (release = ok));
	await page.route('**/lines', async (route) => {
		const response = await route.fetch();
		await held;
		await route.fulfill({ response });
	});
	const sent = page.waitForRequest('**/lines');
	await rail.getByRole('checkbox', { name: 'Erledigt: Kabel' }).click();
	await sent;
	await journal.focus();
	await page.keyboard.press('Control+End');
	await page.keyboard.insertText('\nWeiter');
	release();
	await expect(journal.getByRole('checkbox')).toBeChecked();
	await saved(page);
	await expect(page.getByRole('alert')).toHaveCount(0);
	const stored = await page.request.get(API + '/daily/2026-10-09');
	expect(await stored.json()).toMatchObject({ body: '- [x] Kabel\nWeiter' });
});

/** Local calendar day as YYYY-MM-DD, `offset` days from today. */
function day(offset: number): string {
	const d = new Date();
	d.setDate(d.getDate() + offset);
	return [d.getFullYear(), d.getMonth() + 1, d.getDate()].map((n) => String(n).padStart(2, '0')).join('-');
}

const rail = (page: Page) => page.locator('.rail');
const row = (page: Page, text: string) =>
	rail(page).locator('.task', { has: page.getByRole('button', { name: text, exact: true }) });
const section = (page: Page, name: string) =>
	rail(page).locator('section', { has: page.getByRole('button', { name: new RegExp(`^${name}`) }) });
const choose = (page: Page, name: string | RegExp) => page.getByRole('menuitem', { name }).click();
const body = async (page: Page, id: string) =>
	((await (await page.request.get(`${API}/entries/${id}`)).json()) as { body: string }).body;

test('a right click sets a date; the task hides until then and undo brings it back', async ({ page }) => {
	const note = await create(page, {
		title: 'Menü',
		customer: 'Testkunde',
		body: '# Umbau\n- [ ] Kabel ziehen\n- [ ] Wichtig ⭐'
	});
	await page.goto('/m/desk');
	await rail(page).getByRole('button', { name: 'Übersicht' }).click();
	await section(page, 'Weitere offene').getByRole('button', { name: /^Weitere offene/ }).click();
	await expect(row(page, 'Kabel ziehen')).toContainText('Testkunde · Menü · Umbau');

	await row(page, 'Kabel ziehen').click({ button: 'right' });
	await choose(page, /^In 2 Wochen/);
	await expect.poll(() => body(page, note.id)).toContain(`- [ ] Kabel ziehen ⏳ ${day(14)}\n`);
	await expect(row(page, 'Kabel ziehen')).toHaveCount(0);
	await expect(rail(page).getByRole('button', { name: /1 geplanter Task ausgeblendet/ })).toBeVisible();
	await page.getByRole('button', { name: 'Rückgängig' }).click();
	await expect(row(page, 'Kabel ziehen')).toBeVisible();
	expect(await body(page, note.id)).toBe(note.body);

	// A starred task stays in sight with its date.
	await row(page, 'Wichtig').click({ button: 'right' });
	await choose(page, /^Morgen/);
	await expect(section(page, 'Fokus').locator('.task', { hasText: 'Wichtig' })).toContainText('Morgen');
	await expect.poll(() => body(page, note.id)).toContain(`- [ ] Wichtig ⏳ ${day(1)} ⭐`);

	// The calendar offers today at the earliest; planned tasks can be shown on request.
	await row(page, 'Kabel ziehen').getByRole('button', { name: /Weitere Aktionen/ }).click();
	await choose(page, /^Datum wählen/);
	const menu = page.getByRole('menu', { name: 'Aktionen: Kabel ziehen' });
	await expect(menu.getByRole('button', { name: 'Vorheriger Monat' })).toBeDisabled();
	await menu.getByRole('button', { name: 'Nächster Monat' }).click();
	await menu.getByRole('button', { name: /15\.\d\d\./ }).click();
	await rail(page).getByRole('button', { name: /geplanter Task ausgeblendet/ }).click();
	await expect(section(page, 'Geplant').locator('.task', { hasText: 'Kabel ziehen' })).toBeVisible();
	await page.reload();
	await row(page, 'Kabel ziehen').click({ button: 'right' });
	await choose(page, /^Datum entfernen/);
	await expect(section(page, 'Weitere offene').locator('.task', { hasText: 'Kabel ziehen' })).toBeVisible();
	await rail(page).getByRole('button', { name: 'Einblenden' }).click();
	await page.getByRole('menuitemcheckbox', { name: 'Geplante Tasks' }).click();
	await page.keyboard.press('Escape');

	await row(page, 'Kabel ziehen').getByRole('checkbox').click();
	await expect(row(page, 'Kabel ziehen')).toHaveCount(0);
	await page.getByRole('button', { name: 'Rückgängig' }).last().click();
	await expect(row(page, 'Kabel ziehen')).toBeVisible();
});

test('task notes get a date from the menu and undo restores their status', async ({ page }) => {
	const task = await create(page, { kind: 'task', title: 'Offerte', status: 'waiting', follow_up: day(-1) });
	const state = async () => {
		const entry = (await (await page.request.get(`${API}/entries/${task.id}`)).json()) as Record<string, unknown>;
		return [entry.status, entry.follow_up];
	};
	await page.goto('/m/desk');
	await expect(section(page, 'Fällig').locator('.task', { hasText: 'Offerte' })).toContainText('Seit gestern');
	await row(page, 'Offerte').getByRole('checkbox').click();
	await expect.poll(state).toEqual(['done', null]);
	await page.getByRole('button', { name: 'Rückgängig' }).click();
	await expect.poll(state).toEqual(['waiting', day(-1)]);
	await row(page, 'Offerte').click({ button: 'right' });
	await page.keyboard.press('ArrowDown');
	await page.keyboard.press('ArrowDown');
	await expect(page.getByRole('menuitem', { name: 'In den Fokus' })).toBeFocused();
	await page.keyboard.press('Escape');
	await expect(page.getByRole('menu')).toHaveCount(0);
	await row(page, 'Offerte').click({ button: 'right' });
	await choose(page, /^Morgen/);
	await expect.poll(state).toEqual(['waiting', day(1)]);
	await expect(row(page, 'Offerte')).toHaveCount(0);
});

test('a date set in the overview shows up in the open daily note', async ({ page }) => {
	await page.goto('/m/desk?day=2026-10-10');
	const journal = page.getByRole('textbox', { name: 'Tagesnotiz' });
	await journal.focus();
	await page.keyboard.insertText('- [ ] Fotos ablegen');
	await saved(page);
	await section(page, 'Weitere offene').getByRole('button', { name: /^Weitere offene/ }).click();
	await row(page, 'Fotos ablegen').click({ button: 'right' });
	await choose(page, /^In 2 Wochen/);
	await expect(journal.locator('.cm-stamp')).toHaveText(/^⏳ [A-Z][a-z] \d\d\.\d\d\./);
	await page.getByRole('button', { name: 'Rückgängig' }).click();
	await expect(journal.locator('.cm-stamp')).toHaveCount(0);
	await expect(journal).toContainText('Fotos ablegen');
	await expect(page.getByRole('alert')).toHaveCount(0);
});

const others = (page: Page) => section(page, 'Weitere offene').getByRole('button', { name: /^Weitere offene/ }).click();
const undo = (page: Page) => page.getByRole('button', { name: 'Rückgängig' }).last().click();

test('the menu edits, moves and deletes a task with its nested lines, each with undo', async ({ page }) => {
	const text = '# Umbau\n- [ ] Kabel ⏳ 2026-01-05\n- [ ] Rack\n  - [ ] Schrauben\n- [ ] Rest';
	const note = await create(page, { title: 'Quelle', customer: 'Verwaltung', body: text });
	const target = await create(page, { title: 'Ziel Projekt', customer: 'Verwaltung', project: true, body: '## Start\nText' });
	await page.goto('/m/desk');
	await others(page);

	// Text: Esc drops it, Enter saves it, date and position stay.
	await row(page, 'Kabel').click({ button: 'right' });
	await choose(page, 'Text bearbeiten');
	const field = page.getByRole('textbox', { name: 'Text bearbeiten' });
	await expect(field).toBeFocused();
	await field.fill('Verworfen');
	await field.press('Escape');
	await expect(row(page, 'Kabel')).toBeVisible();
	await row(page, 'Kabel').click({ button: 'right' });
	await choose(page, 'Text bearbeiten');
	await field.fill('Kabel im Keller');
	await field.press('Enter');
	await expect.poll(() => body(page, note.id)).toContain('- [ ] Kabel im Keller ⏳ 2026-01-05\n');
	await undo(page);
	await expect.poll(() => body(page, note.id)).toBe(text);

	// Move: the search narrows the list, nested lines go along.
	await row(page, 'Rack').click({ button: 'right' });
	await choose(page, 'Verschieben nach …');
	await expect(page.getByRole('textbox', { name: 'Notiz oder Projekt suchen' })).toBeFocused();
	await page.keyboard.type('ziel proj');
	await expect(page.locator('.targets .it')).toHaveCount(1);
	await page.keyboard.press('Enter');
	await expect.poll(() => body(page, target.id)).toBe('- [ ] Rack\n  - [ ] Schrauben\n## Start\nText');
	expect(await body(page, note.id)).toBe(text.replace('- [ ] Rack\n  - [ ] Schrauben\n', ''));
	await expect(page.locator('.toast').last()).toContainText('mit 1 eingerückter Zeile');
	await undo(page);
	await expect.poll(() => body(page, note.id)).toBe(text);
	expect(await body(page, target.id)).toBe('## Start\nText');

	await row(page, 'Rack').click({ button: 'right' });
	await choose(page, 'Löschen');
	await expect(row(page, 'Schrauben')).toHaveCount(0);
	await undo(page);
	await expect.poll(() => body(page, note.id)).toBe(text);

	const task = await create(page, { kind: 'task', title: 'Alte Notiz' });
	await row(page, 'Alte Notiz').click({ button: 'right' });
	await expect(page.getByRole('menuitem', { name: 'Verschieben nach …' })).toHaveCount(0);
	await choose(page, 'Task-Notiz löschen …');
	expect((await page.request.get(`${API}/entries/${task.id}`)).status()).toBe(200);
	await choose(page, 'Task-Notiz löschen');
	await expect(row(page, 'Alte Notiz')).toHaveCount(0);
	expect((await page.request.get(`${API}/entries/${task.id}`)).status()).toBe(404);
});

test('moving to and from the open daily note keeps text typed in it', async ({ page }) => {
	const note = await create(page, { title: 'Ablage', body: '- [ ] Telefonat\n- [ ] Bleibt' });
	const today = day(0);
	const daily = async () =>
		((await (await page.request.get(`${API}/daily/${today}`)).json()) as { body: string } | null)?.body ?? null;
	const before = (await (await page.request.get(`${API}/daily/${today}`)).json()) as { id: string; revision: number } | null;
	if (before) {
		await page.request.put(`${API}/daily/${today}`, { headers: HEADERS, data: { id: before.id, revision: before.revision, body: '' } });
	}
	await page.goto('/m/desk');
	await others(page);
	const journal = page.getByRole('textbox', { name: 'Tagesnotiz' });
	const toDaily = async () => {
		await row(page, 'Telefonat').click({ button: 'right' });
		await choose(page, 'Verschieben nach …');
		await choose(page, 'Heutige Tagesnotiz');
	};

	// The day has no note yet: the move creates it, undo removes it again.
	await toDaily();
	await expect(journal).toHaveText('Telefonat');
	await undo(page);
	await expect(journal).toHaveText('');
	await expect.poll(daily).toBe(null);
	expect(await body(page, note.id)).toBe(note.body);

	await journal.focus();
	await page.keyboard.insertText('Oben');
	await saved(page);
	await page.keyboard.insertText(' ergänzt');
	await toDaily();
	await expect.poll(daily).toBe('Oben ergänzt\n- [ ] Telefonat');
	await expect(journal).toContainText('Telefonat');
	await journal.focus();
	await page.keyboard.press('Control+Home');
	await page.keyboard.insertText('Neu ');
	await row(page, 'Telefonat').click({ button: 'right' });
	await choose(page, 'Löschen');
	await expect(journal).toHaveText('Neu Oben ergänzt');
	await undo(page);
	await saved(page);
	await expect.poll(daily).toBe('Neu Oben ergänzt\n- [ ] Telefonat');
	await expect(page.getByRole('alert')).toHaveCount(0);
});
