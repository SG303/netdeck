import { expect, test, type Page } from '@playwright/test';
import { BASE, Server } from './server';

const server = new Server();
test.beforeAll(async () => server.start());
test.afterAll(async () => server.close());

const HEADERS = { Origin: BASE };
const LONG = 'verteiler-ost-unterverteilung-17-notstromversorgung-messprotokoll-halle-2';

async function post(page: Page, path: string, data: unknown): Promise<{ id: number | string }> {
	const response = await page.request.post(BASE + path, { headers: HEADERS, data });
	expect(response.ok(), await response.text()).toBe(true);
	return (await response.json()) as { id: number | string };
}

const inLanguage = (page: Page, language: string) =>
	page.addInitScript((language) => localStorage.setItem('netdeck.ui', JSON.stringify({ language })), language);

for (const language of ['de', 'en']) test(`nothing is cut off on a laptop and at half the width of a screen (${language})`, async ({ page }) => {
	await inLanguage(page, language);
	const session = await post(page, '/api/m/ping/sessions', { name: LONG, customer: 'Beispiel AG', format: 'paste', content: `127.0.0.1 ${LONG}` });
	const note = await post(page, '/api/m/desk/entries', { title: LONG, customer: 'Beispiel AG', body: '- [ ] Prüfen', client: 'x' });
	const survey = await post(page, '/api/m/survey/projects', { name: LONG, customer: 'Beispiel AG', template: 'template.intro' });
	const paths = ['/', '/settings', '/m/ping', '/m/ping/new', `/m/ping/${session.id}`, `/m/ping/${session.id}?tab=targets`, '/m/desk', '/m/desk/tasks', '/m/desk/notes',
		`/m/desk/note/${note.id}`, '/m/mac', '/m/mac?plan=list', '/m/survey', `/m/survey?project=${survey.id}`, '/m/sketch', '/embed/bandwidth'];
	for (const width of [720, 960, 1280]) {
		await page.setViewportSize({ width, height: 900 });
		for (const path of paths) {
			await page.goto(path);
			await expect(page.locator('.side .it')).not.toHaveCount(2);
			await page.waitForTimeout(250);
			const cut = await page.evaluate(() => {
				// Not innerWidth: it grows with the content and hides the fault.
				const { clientWidth, scrollWidth } = document.documentElement;
				const outside = [...document.querySelectorAll('.hdr *, .tbar *, .n, .bottom *')]
					.map((e) => e.getBoundingClientRect())
					.filter((r) => r.width > 0 && r.right > clientWidth + 1);
				const names = [...document.querySelectorAll('.srow .n, .row > .n')].map((e) => e.getBoundingClientRect().width);
				return { page: scrollWidth - clientWidth, outside: outside.length, narrowest: Math.min(999, ...names) };
			});
			expect(cut.page, `${path} at ${width}`).toBe(0);
			expect(cut.outside, `${path} at ${width}`).toBe(0);
			expect(cut.narrowest, `names on ${path} at ${width}`).toBeGreaterThan(100);
		}
	}
});

for (const language of ['de', 'en']) test(`the page keeps still while an assessment is saved (${language})`, async ({ page }) => {
	await inLanguage(page, language);
	const [saved, saving] = language === 'de' ? ['Gespeichert', 'Wird gespeichert …'] : ['Saved', 'Saving …'];
	const { id } = await post(page, '/api/m/survey/projects', { name: 'Ruhig', customer: 'Beispiel AG', template: 'template.intro' });
	await page.route('**/api/m/survey/projects/*', async (route) => {
		if (route.request().method() === 'PATCH') await new Promise((r) => setTimeout(r, 600));
		await route.continue();
	});
	for (const width of [1440, 1280, 1000, 720]) {
		await page.setViewportSize({ width, height: 900 });
		await page.goto(`/m/survey?project=${id}`);
		const answer = page.locator('.survey-list textarea').first();
		await expect(answer).toBeVisible();
		await expect(page.locator('.savestate')).toHaveText(saved);
		const top = async () => (await page.locator('.survey-list').boundingBox())!.y;
		const before = await top();
		await answer.fill(`Antwort bei ${width}`);
		await expect(page.locator('.savestate')).toHaveText(saving);
		expect(await top(), `while saving at ${width}`).toBe(before);
		await expect(page.locator('.savestate')).toHaveText(saved);
		expect(await top(), `after saving at ${width}`).toBe(before);
	}
});

test('a pinned theme is there before the first paint', async ({ page }) => {
	const violations: string[] = [];
	page.on('console', (msg) => msg.text().includes('Content Security Policy') && violations.push(msg.text()));
	await page.emulateMedia({ colorScheme: 'light' });
	await page.goto('/settings');
	await page.getByRole('radio', { name: 'Dunkel' }).click();
	// Without the app itself, only the script in the page can set the theme.
	await page.route('**/_app/**', (route) => route.abort());
	await page.goto('/settings', { waitUntil: 'commit' });
	await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
	expect(violations).toEqual([]);
});

test('tables of the infrastructure keep their words whole', async ({ page }) => {
	const button = (name: string) => page.getByRole('button', { name, exact: true });
	const { id } = await post(page, '/api/m/survey/projects', { name: 'Netz', customer: 'Beispiel AG', template: 'template.intro' });
	await page.goto(`/m/survey?project=${id}`);
	await button('Infrastruktur').click();
	await button('+ Standort').click();
	await page.getByLabel('Standortname').fill('Werk Nord');
	await button('Anlegen').click();
	await button('+ Rack').click();
	await page.getByLabel('Bezeichnung', { exact: true }).fill('Verteiler Ost');
	await button('Speichern').click();
	await expect(button('Gespeichert')).toBeVisible();
	for (const [language, tab, overview, summary] of [['de', 'Infrastruktur', 'Projektübersicht', '1 Standort · 1 Rack · 0 Geräte'], ['en', 'Infrastructure', 'Project overview', '1 site · 1 rack · 0 devices']]) {
		await page.evaluate((language) => localStorage.setItem('netdeck.ui', JSON.stringify({ language })), language);
		for (const width of [1440, 960, 720]) {
			await page.setViewportSize({ width, height: 900 });
			await page.goto(`/m/survey?project=${id}`);
			await button(tab).click();
			await page.getByRole('button', { name: overview }).click();
			await expect(page.locator('.middle')).toContainText(summary);
			await expect(page.locator('.middle table')).toHaveCount(2);
			const broken = await page.locator('.middle').evaluate((view) => {
				const words: string[] = [];
				const walk = document.createTreeWalker(view, NodeFilter.SHOW_TEXT);
				for (let node = walk.nextNode() as Text | null; node; node = walk.nextNode() as Text | null) {
					if (!node.parentElement?.closest('th, td')) continue;
					for (const word of node.data.matchAll(/[\p{L}\d]+/gu)) {
						const range = document.createRange();
						range.setStart(node, word.index);
						range.setEnd(node, word.index + word[0].length);
						if (new Set([...range.getClientRects()].map((r) => Math.round(r.top))).size > 1) words.push(word[0]);
					}
				}
				return words;
			});
			expect(broken, `${language} at ${width}`).toEqual([]);
		}
	}
});
