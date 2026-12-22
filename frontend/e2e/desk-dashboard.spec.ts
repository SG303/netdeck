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
