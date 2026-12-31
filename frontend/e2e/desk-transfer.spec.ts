import { expect } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { API, create, test } from './desk';
import { Server } from './server';

const server = new Server();
test.beforeAll(async () => server.start());
test.afterAll(async () => server.close());

test('preview lists conflicts first, imports links only on confirmation and exports a reusable ZIP', async ({ page }) => {
	const original = await create(page, { title: 'Bestand', body: 'Original' });
	const buffer = execFileSync('uv', ['run', 'python', '-c', `
import io, sys, zipfile
buf = io.BytesIO()
with zipfile.ZipFile(buf, "w") as z:
    z.writestr("Anruf.md", "Siehe [[Bestand|Plan]] und [[Tagesnotiz 01.02.2026|Journal]]")
    z.writestr("Tag.md", "---\\nkind: daily\\ndate: 2026-02-01\\n---\\nTagesbericht")
    z.writestr("Konflikt.md", "---\\nid: ${original.id}\\n---\\nAndere Version")
sys.stdout.buffer.write(buf.getvalue())
`]);
	await page.goto('/m/desk/notes');
	await expect(page.getByRole('heading', { name: 'Notizen' })).toBeVisible();
	await expect(page.getByRole('button', { name: /Importieren|Exportieren/ })).toHaveCount(0);
	await page.goto('/settings');
	const dialog = page.getByRole('dialog', { name: 'Desk importieren' });
	await page.getByRole('button', { name: 'Importieren' }).click();
	await dialog.getByLabel('ZIP wählen').setInputFiles({ name: 'Notizen.zip', mimeType: 'application/zip', buffer });
	await expect(dialog.locator('.issues p').first()).toContainText('abweichender Inhalt');
	expect(await (await page.request.get(API + '/entries')).json()).toMatchObject({ items: [{ id: original.id }] });
	await dialog.getByRole('button', { name: 'Jetzt importieren' }).click();
	await expect(dialog).toBeHidden();
	await page.goto('/m/desk/notes');
	await page.getByRole('row').filter({ hasText: 'Anruf' }).click();
	await page.locator('.cm-link', { hasText: 'Journal' }).click({ modifiers: ['Control'] });
	await expect(page.getByRole('textbox', { name: 'Tagesnotiz' })).toHaveText('Tagesbericht');
	await page.getByRole('link', { name: 'Notizen' }).click();
	await page.getByRole('row').filter({ hasText: 'Anruf' }).click();
	await expect(page.locator('.cm-link').first()).toHaveText('Plan');
	await page.locator('.cm-link').first().click({ modifiers: ['Control'] });
	await expect(page).toHaveURL(new RegExp(original.id + '$'));
	await expect(page.locator('.cm-content')).toHaveText('Original');
	await page.goto('/settings');
	await page.getByRole('button', { name: 'Exportieren' }).click();
	const pending = page.waitForEvent('download');
	await page.getByRole('link', { name: 'ZIP herunterladen' }).click();
	const file = await pending;
	expect(file.suggestedFilename()).toMatch(/^desk-.*\.zip$/);
	await page.getByRole('button', { name: 'Importieren' }).click();
	await dialog.getByLabel('ZIP wählen').setInputFiles(await file.path());
	await expect(dialog.getByText('Identisch, übersprungen').locator('xpath=following-sibling::dd[1]')).toHaveText('3');
	await expect(dialog.getByRole('button', { name: 'Jetzt importieren' })).toBeDisabled();
	const cancelled = page.waitForResponse((r) => r.url().startsWith(API + '/transfer/') && r.request().method() === 'DELETE');
	await dialog.getByRole('button', { name: 'Abbrechen' }).click();
	expect((await cancelled).ok()).toBeTruthy();
});
