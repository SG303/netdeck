// Desk tasks (issue #25, stage 2) in the built UI against a real server.
import { expect, type Page } from '@playwright/test';
import { API, content, create, HEADERS, load, mode, saved, setVim, stored, test } from './desk';
import { Server } from './server';

const server = new Server();
test.use({ viewport: { width: 1440, height: 1100 } });
test.beforeAll(async () => server.start());
test.afterAll(async () => server.close());

const LIFECYCLE = '# Planung\n- [ ] Portplan\n- [ ] Optiken\n\n# Umstellung\n- [ ] Uplinks\n- [ ] Abnahme';
const task = (page: Page, text: string) => page.locator('.task', { has: page.getByRole('button', { name: text, exact: true }) });
const panel = (page: Page) => page.getByRole('complementary', { name: 'Auswahl' });

async function tasks(page: Page, selection = 'all') {
	await page.goto(`/m/desk/tasks?sel=${selection}`);
	await expect(page.getByRole('heading', { name: 'Tasks' })).toBeVisible();
}

function pad(n: number) {
	return String(n).padStart(2, '0');
}

function day(offset: number): string {
	const d = new Date();
	d.setDate(d.getDate() + offset);
	return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

test('a project note shows its tasks per phase; check-off and star change one line', async ({ page }) => {
	const note = await create(page, { title: 'Lifecycle Testkunde', customer: 'Testkunde', project: true, body: LIFECYCLE });
	await tasks(page);
	await panel(page).getByRole('button', { name: /Lifecycle Testkunde/ }).click();
	await expect(page).toHaveURL(new RegExp(`sel=entry%3A${note.id}|sel=entry:${note.id}`));
	const phases = page.locator('.phase');
	await expect(phases).toHaveText(['Planung 2', 'Umstellung 2']);

	await task(page, 'Portplan').getByRole('checkbox').click(); // the server's answer sets the box
	await expect.poll(() => stored(page, note.id)).toBe(LIFECYCLE.replace('- [ ] Portplan', '- [x] Portplan'));
	await expect(task(page, 'Portplan')).toHaveCount(0); // done tasks are hidden
	await page.getByRole('button', { name: 'Einblenden' }).click();
	await page.getByRole('menuitemcheckbox', { name: 'Erledigte Tasks' }).click();
	await page.keyboard.press('Escape');
	await expect(task(page, 'Portplan').getByRole('checkbox')).toBeChecked();

	await task(page, 'Uplinks').getByRole('button', { name: 'Fokus: Uplinks' }).click();
	await expect.poll(() => stored(page, note.id)).toContain('- [ ] Uplinks ⭐\n');
	await panel(page).getByRole('button', { name: /Fokus/ }).click();
	await expect(task(page, 'Uplinks')).toContainText('Testkunde · Lifecycle Testkunde · Umstellung');

	await panel(page).getByRole('button', { name: /Projekte/ }).click();
	const project = page.locator('.project', { hasText: 'Lifecycle Testkunde' });
	await expect(project.locator('.total')).toHaveText('Plan 1 / 4');
	await project.getByRole('button', { name: 'Lifecycle Testkunde einklappen' }).click();
	await expect(project.locator('.task')).toHaveCount(0);
	await expect(project.locator('.bar')).toHaveCount(2);
	await page.reload();
	await expect(page.locator('.project', { hasText: 'Lifecycle Testkunde' }).locator('.task')).toHaveCount(0);
	await page.getByRole('button', { name: 'Alle ausklappen' }).click();
	await expect(page.locator('.project', { hasText: 'Lifecycle Testkunde' }).locator('.task')).not.toHaveCount(0);
});

test('a changed line is refused with a notice', async ({ page }) => {
	const note = await create(page, { title: 'Veraltet', body: '- [ ] Erste\n- [ ] Zweite' });
	await tasks(page, `entry:${note.id}`);
	await expect(task(page, 'Zweite')).toBeVisible();
	const current = await load(page, note.id);
	const changed = await page.request.put(`${API}/entries/${note.id}`, {
		data: { title: 'Veraltet', status: 'active', body: '- [ ] Neu\n- [ ] Erste\n- [ ] Zweite', revision: current.revision, client: 'test' },
		headers: HEADERS
	});
	expect(changed.ok()).toBe(true);
	// The view may already show the new line; a stale click is refused either way.
	const response = await page.request.post(`${API}/entries/${note.id}/lines`, {
		data: { line: 1, expected: '- [ ] Zweite', op: 'toggle' },
		headers: HEADERS
	});
	expect(response.status()).toBe(409);
	await expect(task(page, 'Neu')).toBeVisible();
	expect(await stored(page, note.id)).toBe('- [ ] Neu\n- [ ] Erste\n- [ ] Zweite');
});

test('All shows compact task notes, nested steps and collapsible projects', async ({ page }) => {
	await create(page, { kind: 'task', title: 'Rückruf', customer: 'ABC', body: '- [ ] Nummer prüfen' });
	const project = await create(page, { title: 'Umbau', project: true, body: '# Start\n- [ ] Termin' });
	await create(page, { kind: 'task', title: 'Anfrage', in_project: project.id });
	const linked = await create(page, { kind: 'task', title: 'Freigabe', in_project: project.id });
	await create(page, { title: 'Anruf', body: `- [Freigabe](desk:${linked.id})` });
	await tasks(page);
	await expect(task(page, 'Freigabe')).toContainText('Umbau');
	const main = page.locator('.main');
	await expect(main.getByText('Rückruf', { exact: true })).toHaveCount(1);
	await expect(task(page, 'Rückruf')).toContainText('ABC');
	await expect(task(page, 'Nummer prüfen')).toHaveClass(/nested/);
	await expect(main.getByText('Allgemein', { exact: true })).toHaveCount(0);
	await task(page, 'Rückruf').getByRole('button', { name: /Weitere Aktionen/ }).click();
	await expect(page.getByRole('menuitem', { name: 'Kopieren' })).toBeVisible();
	await page.keyboard.press('Escape');
	await expect(main.getByText('Anfrage', { exact: true })).toHaveCount(1);
	const projectBlock = main.getByRole('region', { name: 'Umbau' });
	await expect(projectBlock).toContainText('2 offen');
	await expect(projectBlock.getByText('Weitere Tasks')).toBeVisible();
	await projectBlock.getByRole('button', { name: 'Umbau einklappen' }).click();
	await expect(task(page, 'Anfrage')).toHaveCount(0);
	await expect(task(page, 'Termin')).toHaveCount(0);
	await expect(task(page, 'Rückruf')).toBeVisible();
});

test('Alt+N opens a new note and ignores AltGr', async ({ page }) => {
	await tasks(page);
	await page.keyboard.press('Control+Alt+n');
	await expect(page).toHaveURL(/\/m\/desk\/tasks\?sel=all$/);
	await page.keyboard.press('Alt+n');
	await expect(page).toHaveURL(/\/m\/desk\/note\/new$/);
	await expect(page.getByRole('textbox', { name: 'Titel' })).toBeFocused();
});

test('Alt+T creates a task note; waiting with yesterday puts it first under Mit Datum', async ({ page }) => {
	const other = await create(page, { kind: 'task', title: 'Später nachfassen', status: 'waiting' });
	await page.request.put(`${API}/entries/${other.id}`, {
		data: { title: other.title, status: 'waiting', follow_up: day(5), revision: other.revision },
		headers: HEADERS
	});
	await tasks(page);
	await page.keyboard.press('Control+Alt+t'); // AltGr on Windows is no shortcut
	await expect(page.getByRole('dialog', { name: 'Neuer Task' })).toHaveCount(0);
	await page.keyboard.press('Alt+t');
	const dialog = page.getByRole('dialog', { name: 'Neuer Task' });
	await expect(dialog.getByLabel('Titel')).toBeFocused();
	await page.keyboard.type('Lieferfrist anfragen');
	await dialog.getByLabel('Kunde').fill('Beispiel AG');
	await page.keyboard.press('Enter');
	await expect(dialog).toHaveCount(0);
	await expect(page).toHaveURL(/\/m\/desk\/tasks/);
	await page.getByRole('status').getByRole('link', { name: 'Öffnen' }).click();

	const properties = page.getByRole('complementary', { name: 'Eigenschaften' });
	await properties.getByLabel('Status').selectOption('Wartend');
	await expect(properties.getByLabel('Nachfassen')).not.toHaveValue('');
	await properties.getByLabel('Nachfassen').fill(day(-1));
	await saved(page);
	const id = page.url().split('/').at(-1)!;
	const saved_ = await load(page, id);
	expect([saved_.kind, saved_.status, saved_.follow_up, saved_.customer]).toEqual(['task', 'waiting', day(-1), 'Beispiel AG']);

	await tasks(page, 'follow');
	const rows = page.locator('.body .task');
	await expect(rows.first()).toContainText('Lieferfrist anfragen');
	await expect(rows.first()).toContainText('Seit gestern');
	await expect(rows.nth(1)).toContainText('Später nachfassen');
});

test('Alt+T works in every Vim mode of the editor', async ({ page }) => {
	await setVim(page, true);
	try {
		const note = await create(page, { title: 'Vim', body: '' });
		await page.goto(`/m/desk/note/${note.id}`);
		await content(page).focus();
		const dialog = page.getByRole('dialog', { name: 'Neuer Task' });
		for (const [keys, label] of [
			['', 'NORMAL'],
			['i', 'INSERT'],
			['Escape v', 'VISUAL']
		] as const) {
			for (const key of keys.split(' ').filter(Boolean)) await page.keyboard.press(key);
			await expect(mode(page)).toContainText(label);
			await page.keyboard.press('Alt+t');
			await expect(dialog.getByLabel('Titel')).toBeFocused();
			await page.keyboard.press('Escape');
			await expect(dialog).toHaveCount(0);
			await content(page).focus();
		}
		expect(await stored(page, note.id)).toBe('');
	} finally {
		await setVim(page, false);
	}
});

test('Alt+A turns lines into tasks and back', async ({ page }) => {
	const note = await create(page, { title: 'Kürzel', body: '' });
	await page.goto(`/m/desk/note/${note.id}`);
	await content(page).focus();
	const body = () => stored(page, note.id);
	await page.keyboard.press('Alt+a');
	await page.keyboard.type('Erster');
	await page.keyboard.press('Enter');
	await page.keyboard.type('Zweiter');
	await expect.poll(body).toBe('- [ ] Erster\n- [ ] Zweiter');
	await page.keyboard.press('Alt+a');
	await expect.poll(body).toBe('- [ ] Erster\n- Zweiter');

	// A mixed selection becomes tasks, a second press removes all checkboxes, undo restores them.
	await page.keyboard.press('Control+End');
	await page.keyboard.insertText('\n\nDritter');
	await page.keyboard.press('Control+a');
	await page.keyboard.press('Alt+a');
	await expect.poll(body).toBe('- [ ] Erster\n- [ ] Zweiter\n\n- [ ] Dritter');
	await page.keyboard.press('Alt+a');
	await expect.poll(body).toBe('- Erster\n- Zweiter\n\n- Dritter');
	await page.keyboard.press('Control+z');
	await expect.poll(body).toBe('- [ ] Erster\n- [ ] Zweiter\n\n- [ ] Dritter');
});

test('Alt+A leaves references to task notes unchanged', async ({ page }) => {
	const task = await create(page, { kind: 'task', title: 'Rückruf' });
	const link = `- [Rückruf](desk:${task.id})`;
	const note = await create(page, { title: 'Verweis', body: `${link}\nText` });
	await page.goto(`/m/desk/note/${note.id}`);
	await content(page).focus();
	await page.keyboard.press('Control+Home');
	await page.keyboard.press('Alt+a');
	await expect(page.getByText('Verweise auf Task-Notizen bleiben unverändert.')).toBeVisible();
	await page.keyboard.press('Control+a');
	await page.keyboard.press('Alt+a');
	await expect.poll(() => stored(page, note.id)).toBe(`${link}\n- [ ] Text`);
});

test('Alt+A works in every Vim mode of the editor', async ({ page }) => {
	await setVim(page, true);
	try {
		const note = await create(page, { title: 'Vim', body: 'Eins\nZwei\nDrei' });
		await page.goto(`/m/desk/note/${note.id}`);
		await content(page).focus();
		const body = () => stored(page, note.id);
		await expect(mode(page)).toContainText('NORMAL');
		await page.keyboard.press('Alt+a');
		await expect.poll(body).toBe('- [ ] Eins\nZwei\nDrei');
		await page.keyboard.press('j');
		await page.keyboard.press('Shift+V');
		await page.keyboard.press('j');
		await expect(mode(page)).toContainText('VISUAL LINE');
		await page.keyboard.press('Alt+a');
		await expect.poll(body).toBe('- [ ] Eins\n- [ ] Zwei\n- [ ] Drei');
		await page.keyboard.press('Escape');
		await page.keyboard.press('Shift+G');
		await page.keyboard.press('Shift+A');
		await expect(mode(page)).toContainText('INSERT');
		await page.keyboard.press('Enter');
		await page.keyboard.type('Vier');
		await expect.poll(body).toMatch(/Drei\n- \[ \] Vier$/);
		await page.keyboard.press('Alt+a');
		await expect.poll(body).toMatch(/Drei\n- Vier$/);
	} finally {
		await setVim(page, false);
	}
});

test('promotion, "+ Task" and opening a task at its line', async ({ page }) => {
	const body = '# Planung\n- [ ] Portplan\n\n# Umstellung\nText\n\n# Abnahme\n- [ ] Messen ⭐';
	const note = await create(page, { title: 'Promotion', customer: 'Beispiel AG', ticket: 'CHA-1', body });
	await tasks(page, `entry:${note.id}`);

	await task(page, 'Messen').click({ button: 'right' });
	await page.getByRole('menuitem', { name: 'Als Task-Notiz anlegen' }).click();
	await expect(task(page, 'Messen')).toContainText('Task-Notiz');
	const promoted = await stored(page, note.id);
	const id = /\[Messen\]\(desk:([0-9a-f-]{36})\)/.exec(promoted)![1];
	const created = await load(page, id);
	expect([created.kind, created.title, created.customer, created.starred]).toEqual(['task', 'Messen', 'Beispiel AG', true]);
	await expect(page.locator('.task', { hasText: 'Messen' })).toHaveCount(1);

	// "+ Task" in a phase without tasks: after its last line; Enter keeps the input open.
	const umstellung = page.locator('.phase', { hasText: 'Umstellung' });
	await expect(umstellung).toBeVisible();
	await page.getByRole('button', { name: 'Task in Umstellung hinzufügen' }).click();
	const input = page.getByRole('textbox', { name: 'Neuer Task in Umstellung' });
	await input.fill('Uplinks stecken');
	await input.press('Enter');
	await expect(task(page, 'Uplinks stecken')).toBeVisible();
	await expect(input).toBeFocused();
	await input.fill('Ports prüfen');
	await input.press('Enter');
	await expect(task(page, 'Ports prüfen')).toBeVisible();
	await input.press('Escape');
	await expect(input).toHaveCount(0);
	expect(await stored(page, note.id)).toBe(
		promoted.replace('# Umstellung\nText\n', '# Umstellung\nText\n- [ ] Uplinks stecken\n- [ ] Ports prüfen\n')
	);

	// The text opens the note at that line; "Zurück zu Tasks" returns to the selection.
	await task(page, 'Ports prüfen').getByRole('button', { name: 'Ports prüfen', exact: true }).click();
	await expect(page).toHaveURL(new RegExp(`/m/desk/note/${note.id}\\?line=6`));
	await expect(page.locator('.cm-flash')).toContainText('Ports prüfen');
	await expect(content(page)).toBeFocused();
	await page.getByRole('button', { name: 'Zurück zu Tasks' }).click();
	await expect(page).toHaveURL(new RegExp(`/m/desk/tasks\\?sel=entry`));
	await expect(task(page, 'Ports prüfen')).toBeVisible();
	await task(page, 'Messen').getByRole('button', { name: 'Messen', exact: true }).click();
	await expect(page).toHaveURL(new RegExp(`/m/desk/note/${id}\\?from=tasks$`));
});

test('the way back restores filters, the opened task and notes with unsaved text', async ({ page }) => {
	const body = Array.from({ length: 40 }, (_, i) => `- [ ] Schritt ${i + 1} ⭐`).join('\n');
	const note = await create(page, { title: 'Lange Liste', customer: 'Rückweg AG', body: `${body}\n- [ ] Ohne Stern` });
	await tasks(page);
	await page.getByRole('button', { name: 'Nur Fokus' }).click();
	await page.getByLabel('Kunde', { exact: true }).selectOption('Rückweg AG');
	await expect(page.locator('.body .task')).toHaveCount(40);
	const target = page.getByRole('button', { name: 'Schritt 35', exact: true });
	await target.click();
	await expect(content(page)).toBeFocused();
	// Leaving with unsaved text saves first and still goes back in the history.
	await page.keyboard.insertText('\nMessung geprüft');
	await page.getByRole('button', { name: 'Zurück zu Tasks' }).click();
	await expect(page.locator('.body .task')).toHaveCount(40);
	await expect(page.getByRole('button', { name: 'Nur Fokus' })).toHaveAttribute('aria-pressed', 'true');
	await expect.poll(() => page.locator('.main').evaluate((e) => e.scrollTop)).toBeGreaterThan(200);
	await expect(page.locator('.text:focus')).toContainText('Schritt 35');
	expect(await stored(page, note.id)).toContain('Schritt 35 ⭐\nMessung geprüft\n');
	await page.goForward();
	await expect(page).toHaveURL(new RegExp(note.id));
});

test('undo after ticking a waiting task note restores its follow-up date', async ({ page }) => {
	const entry = await create(page, { kind: 'task', title: 'Liefertermin', status: 'waiting', follow_up: day(3) });
	const state = async () => {
		const { status, follow_up } = await load(page, entry.id);
		return [status, follow_up];
	};
	await tasks(page, 'follow');
	await task(page, 'Liefertermin').getByRole('checkbox').click();
	await expect.poll(state).toEqual(['done', null]);
	await expect(task(page, 'Liefertermin')).toHaveCount(0);
	await page.getByRole('button', { name: 'Rückgängig' }).click();
	await expect.poll(state).toEqual(['waiting', day(3)]);
	await expect(task(page, 'Liefertermin')).toBeVisible();
});

test('every task keeps a readable title and the header its buttons in narrow windows', async ({ page }) => {
	const text = 'Zertifikat für das Portal erneuern und dem Kunden bestätigen';
	const project = await create(page, { title: 'Schmales Projekt', customer: 'Beispiel AG', ticket: 'CHA-7', project: true, body: `# Planung\n- [ ] ${text} ⏳ ${day(-1)} ⭐` });
	for (const width of [700, 860, 960, 1024]) {
		await page.setViewportSize({ width, height: 800 });
		for (const selection of ['all', 'projects', `entry:${project.id}`]) {
			await tasks(page, selection);
			await expect(task(page, text)).toBeVisible();
			const layout = await page.evaluate(() => {
				const box = (selector: string) =>
					[...document.querySelectorAll(selector)].map((e) => e.getBoundingClientRect()).filter((r) => r.width);
				const main = document.querySelector('.main')!;
				return {
					title: Math.min(...box('.task .text').map((r) => r.width)),
					overflow: main.scrollWidth - main.clientWidth,
					tabs: Math.max(...box('.tabs a').map((r) => r.right)),
					actions: Math.min(...box('.hdr > .btn.out').map((r) => r.left))
				};
			});
			expect(layout.title, `${selection} at ${width}`).toBeGreaterThan(160);
			expect(layout.overflow).toBe(0);
			expect(layout.tabs).toBeLessThanOrEqual(layout.actions);
		}
	}
});
