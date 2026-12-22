import { expect } from '@playwright/test';
import { API, create, HEADERS, saved, setVim, test } from './desk';
import { Server } from './server';

const server = new Server();
test.beforeAll(async () => server.start());
test.afterAll(async () => server.stop());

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

test('the right column lists all tasks and works with the open daily note', async ({ page }) => {
	const note = await create(page, { title: 'Standort', customer: 'Beispiel AG', body: '- [ ] Patchen' });
	await create(page, { kind: 'task', title: 'Rückruf', customer: 'Testkunde' });
	await page.goto('/m/desk');
	const journal = page.getByRole('textbox', { name: 'Tagesnotiz' });
	const rail = page.locator('.rail');
	const row = (text: string) => rail.getByRole('button', { name: text, exact: true });
	await expect(rail.getByRole('button', { name: /^Liegengeblieben/ })).toBeVisible();
	await rail.getByRole('button', { name: /^Alle Tasks/ }).click();
	await expect(rail.getByRole('button', { name: /^Liegengeblieben/ })).toHaveCount(0);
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
	await expect(row('Rückruf')).toBeVisible(); // the tab is remembered
	await rail.getByRole('button', { name: 'Übersicht' }).click();
	await expect(rail.getByRole('button', { name: /^Liegengeblieben/ })).toBeVisible();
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
