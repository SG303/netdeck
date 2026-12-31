import { expect, test, type Page } from '@playwright/test';
import { Server } from './server';

const server = new Server();
test.beforeAll(() => server.start());
test.afterAll(() => server.close());

async function create(page: Page, name: string) {
	await page.goto('/');
	await page.locator('a.lrow[href="/m/survey"]').click();
	await page.getByRole('link', { name: 'Neue Aufnahme' }).click();
	await page.getByLabel('Kunde', { exact: true }).fill('Beispiel AG');
	await page.getByLabel('Projektname').fill(name);
	await expect(page.getByLabel('Projektvorlage').locator('option')).toHaveCount(15);
	await page.getByRole('button', { name: 'Aufnahme erstellen' }).click();
	await expect(page.locator('[data-question]')).toHaveCount(15);
}

const saved = (page: Page) => expect(page.getByRole('button', { name: 'Gespeichert', exact: true })).toBeVisible();
const workflow = (page: Page) => page.getByRole('textbox', { name: /Welche Arbeitsabläufe/ });
const area = (page: Page) => page.getByLabel('Arbeitsbereich', { exact: true });

test('rapid edits, shared answers, local overrides and restart', async ({ page }) => {
	const errors: string[] = [];
	page.on('pageerror', e => errors.push(e.message));
	page.on('console', msg => { if (msg.text().includes('Content Security Policy')) errors.push(msg.text()); });
	await create(page, 'Interview');
	await page.getByRole('textbox', { name: /Was macht Ihr Unternehmen/ }).fill('Versand');
	await page.locator('[data-question="ops.support.today"]').getByRole('textbox').first().fill('Lager');
	await workflow(page).fill('Wareneingang');
	await page.getByRole('button', { name: 'Notizen', exact: true }).click();
	await page.getByLabel('Interne Notizen').fill('Pläne anfragen');
	await page.getByText('Standorte & Objekte', { exact: true }).click();
	for (const name of ['Nord', 'Süd']) {
		await page.getByLabel('Neuer Standort').fill(name);
		await page.getByRole('button', { name: 'Standort hinzufügen' }).click();
	}
	await page.getByRole('button', { name: 'Übernehmen', exact: true }).click();
	await area(page).selectOption({ label: 'Nord' });
	await expect(workflow(page)).toHaveValue('Wareneingang');
	await workflow(page).fill('Spedition');
	await area(page).selectOption({ label: 'Süd' });
	await expect(workflow(page)).toHaveValue('Wareneingang');
	await area(page).selectOption({ label: 'Nord' });
	await expect(workflow(page)).toHaveValue('Spedition');
	await page.getByRole('link', { name: 'Bestandesaufnahme', exact: true }).last().click();
	await expect(page.getByRole('link', { name: /Interview/ })).toBeVisible();
	await server.stop();
	await server.start();
	await page.reload();
	await page.getByRole('link', { name: /Interview/ }).click();
	await expect(workflow(page)).toHaveValue('Spedition');
	await page.getByRole('button', { name: 'Projektwert übernehmen' }).click();
	await expect(workflow(page)).toHaveValue('Wareneingang');
	await page.getByLabel('Aufnahme durchsuchen').fill('Pläne');
	await page.getByText('Treffer in Notizen').click();
	await expect(page.getByLabel('Interne Notizen')).toHaveValue('Pläne anfragen');
	await page.getByLabel('Aufnahme durchsuchen').fill('Lager');
	await expect(page.locator('[data-question="ops.support.today"]').getByRole('textbox').first()).toHaveValue('Lager');
	await saved(page);
	expect(errors).toEqual([]);
});

test('stale tab retains input and merges independent fields', async ({ page, context }) => {
	await create(page, 'Konflikt');
	const other = await context.newPage();
	await other.goto(page.url());
	await expect(workflow(other)).toBeVisible();
	await workflow(page).fill('Erste Eingabe');
	await page.getByRole('textbox', { name: /Was macht Ihr Unternehmen/ }).fill('Produktion');
	await saved(page);
	await workflow(other).fill('Zweite Eingabe');
	await other.getByText('Änderungen vergleichen').click();
	await expect(other.getByRole('alert')).toContainText('Erste Eingabe');
	await expect(workflow(other)).toHaveValue('Zweite Eingabe');
	await other.getByText('Eigene Änderungen übernehmen').click();
	await saved(other);
	await other.reload();
	await expect(workflow(other)).toHaveValue('Zweite Eingabe');
	await expect(other.getByRole('textbox', { name: /Was macht Ihr Unternehmen/ })).toHaveValue('Produktion');
});

test('individual questions on a rack and cross-project filters', async ({ page }) => {
	await create(page, 'Verteiler');
	await page.getByText('Standorte & Objekte', { exact: true }).click();
	await page.getByLabel('Neuer Standort').fill('West');
	await page.getByRole('button', { name: 'Standort hinzufügen' }).click();
	await page.getByLabel('Neues Objekt').fill('W1');
	await page.getByText('Objekt hinzufügen').click();
	await page.getByText('Übernehmen', { exact: true }).click();
	await page.getByText('Umfang', { exact: true }).click();
	await page.getByText('Einzelfragen', { exact: true }).click();
	await page.getByLabel('Fragenkatalog durchsuchen').fill('lan.ports.strategy');
	await page.locator('.survey-choice select').selectOption('include');
	await page.getByText('Übernehmen', { exact: true }).click();
	await area(page).selectOption({ label: 'Rack · W1' });
	const strategy = page.getByRole('combobox', { name: /Welche Vorgabe bestimmt/ });
	await strategy.selectOption('used');
	await page.getByLabel('Später', { exact: true }).check();
	await saved(page);
	await page.getByLabel('Fragen filtern').selectOption('later');
	await expect(strategy).toHaveValue('used');
	await expect(page.locator('[data-question]')).toHaveCount(1);
	await page.reload();
	await expect(strategy).toHaveValue('used');
});

test('per-topic depth restores answers and editing an open question keeps focus', async ({ page }) => {
	await create(page, 'Vertiefung');
	const depth = async (value: string, expand = false) => {
		await page.getByText('Umfang', { exact: true }).click();
		if (expand) await page.locator('.survey-choice').filter({ hasText: 'Projektauftrag' }).getByLabel('Erweitern').check();
		await page.getByLabel('Tiefe Projektauftrag').selectOption(value);
		await page.getByRole('button', { name: 'Übernehmen', exact: true }).click();
		await saved(page);
	};
	await depth('standard', true);
	const field = page.getByRole('textbox', { name: /Was erledigt Ihr Team selbst/ });
	await page.getByLabel('Fragen filtern').selectOption('open');
	await field.fill('Montage');
	await saved(page);
	await expect(field).toBeFocused();
	await field.pressSequentially(' intern');
	await page.getByLabel('Fragen filtern').selectOption('');
	await depth('compact');
	await expect(field).toHaveCount(0);
	await depth('standard');
	await expect(field).toHaveValue('Montage intern');
});

test('answer controls persist dates, ranges, documents, room references and explicit negatives', async ({ page }) => {
	// Personal questions can refer to a room. The bundled catalog has no such question.
	await page.goto('/');
	const library = '/api/m/survey/library', headers = { Origin: new URL(page.url()).origin };
	type Catalog = { revision: number; generation: number; standard: { questions: { id: string }[] } };
	const { revision, generation, standard } = await (await page.request.get(library)).json() as Catalog;
	const base = standard.questions.find(v => v.id === 'lan.ports.used');
	const custom = { ...base, id: 'personal.questions.room', title: 'In welchem Raum steht der Verteiler?', answer: { type: 'object_reference', object_type: 'room' } };
	const added = await page.request.put(library, { headers, data: { revision, generation, personal: { format_version: '1.2', questions: [custom] } } });
	expect(added.ok()).toBe(true);
	await create(page, 'Details');
	const site = 'a'.repeat(32), room = 'b'.repeat(32), rack = 'c'.repeat(32);
	const url = '/api/m/survey/projects/' + new URL(page.url()).searchParams.get('project');
	const response = await page.request.patch(url, {
		headers: { Origin: new URL(page.url()).origin },
		data: {
			revision: 1, sites: { [site]: 'Ost' }, objects: {
				[room]: { name: 'Technikraum', site, kind: 'room' }, [rack]: { name: 'R1', site, kind: 'rack' }
			}, fields: {
				scope: {
					depth: 'compact', topics: [], include: [
						'general.evidence.issues', 'general.brief.kind', 'general.evidence.evidence', 'commercial.terms.deadline',
						'passive.copper.runs', 'personal.questions.room', 'lan.ports.used', 'security.zones.owner'
					]
				}, position: { view: 'all', context: 'all' }
			}
		}
	});
	expect(response.ok()).toBe(true);
	await page.reload();
	const q = (id: string) => page.locator('[data-question="' + id + '"]');
	await q('general.evidence.issues').getByText('Nein', { exact: true }).click();
	await q('general.brief.kind').getByLabel('Lifecycle').check();
	await q('general.brief.kind').getByLabel('Erweiterung').check();
	await q('general.evidence.evidence').locator('select.input[aria-label]').selectOption('outstanding');
	await q('commercial.terms.deadline').locator('input[type=date]').fill('2027-05-21');
	await q('security.zones.owner').getByRole('textbox').fill('Betrieb');
	await q('personal.questions.room').locator('select.input[aria-label]').selectOption(room);
	await q('lan.ports.used').getByRole('spinbutton').fill('0');
	await q('passive.copper.runs').getByLabel('Von').fill('0');
	await saved(page);
	await page.reload();
	await expect(q('passive.copper.runs').getByLabel('Von')).toHaveValue('0');
	await q('passive.copper.runs').getByLabel('Bis').fill('32.5');
	await saved(page);
	// Lifecycle and expansion each add one open question.
	await expect(q('migration.cutover.precheck')).toHaveCount(1);
	await expect(q('general.business.future')).toHaveCount(1);
	await expect(page.locator('.survey-rail')).toContainText('7 / 10');
	await page.reload();
	await expect(q('general.evidence.issues').getByText('Nein', { exact: true })).toHaveAttribute('aria-pressed', 'true');
	await expect(q('passive.copper.runs').getByLabel('Bis')).toHaveValue('32.5');
	await expect(q('personal.questions.room').locator('select.input[aria-label]')).toHaveValue(room);
	await expect(q('general.brief.kind').getByLabel('Lifecycle')).toBeChecked();
});

async function withQuestions(page: Page, questions: string[]) {
	await create(page, 'Beratung');
	const path = '/api/m/survey/projects/' + new URL(page.url()).searchParams.get('project');
	const response = await page.request.patch(path, {
		headers: { Origin: new URL(page.url()).origin },
		data: { revision: 1, fields: { scope: { depth: 'compact', topics: [], include: questions } } }
	});
	expect(response.ok()).toBe(true);
	await page.reload();
	await expect(page.locator('.survey-advisor')).toBeVisible();
}

test('scanner interview explains dependencies, requests consent and creates an editable task', async ({ page }) => {
	await withQuestions(page, ['site.layout.usage', 'wlan.clients.handheld_scanners']);
	const advisor = page.locator('.survey-advisor');
	const q = (id: string) => page.locator('[data-question="' + id + '"]');
	await q('site.layout.usage').getByLabel('Lager', { exact: true }).check();
	await q('wlan.clients.handheld_scanners').getByText('Ja', { exact: true }).click();
	await saved(page);
	await expect(q('wlan.roaming.requirements')).toHaveCount(1);
	await expect(advisor).toContainText('Datenblätter und Softwarestände');
	await expect(advisor).toContainText('Repräsentative Scanner');
	await q('wlan.roaming.requirements').locator('.survey-reasons summary').click();
	await expect(q('wlan.roaming.requirements').locator('.survey-reasons')).toContainText('Lager');
	await page.getByRole('button', { name: 'Technische Aufnahme', exact: true }).click();
	await expect(q('wlan.handheld_details.stock')).toHaveCount(0);
	await advisor.getByText('Thema aktivieren', { exact: true }).click();
	await expect(q('wlan.handheld_details.stock')).toBeVisible();
	await advisor.locator('.ad-item').filter({ hasText: 'Repräsentative Scanner' }).getByText('Übernehmen …').click();
	const dialog = page.getByRole('dialog');
	await dialog.getByLabel('Beschreibung').fill('Testgeräte bereitstellen');
	await dialog.getByLabel('Zuständig').selectOption('customer');
	await dialog.getByLabel('Fällig am').fill('2027-01-12');
	await dialog.getByLabel(/Beschreibung und Termin/).check();
	await dialog.getByLabel('Fällig am').fill('2027-01-13');
	await expect(dialog.getByLabel(/Beschreibung und Termin/)).not.toBeChecked();
	await dialog.getByLabel('Fällig am').fill('2027-01-12');
	await dialog.getByText('Pendenz erfassen').click();
	await saved(page);
	await page.reload();
	await page.getByText('Übersicht & Pendenzen').click();
	await expect(advisor).toContainText('Testgeräte bereitstellen');
	await expect(advisor).toContainText('Kunde · Offen · 12.01.2027');
	await expect(advisor.getByText(/Repräsentative Scanner/)).toHaveCount(0);
	await advisor.getByText('Bearbeiten', { exact: true }).click();
	await dialog.getByLabel('Bearbeitungsstand').selectOption('resolved');
	await dialog.getByText('Speichern', { exact: true }).click();
	await saved(page);
	await expect(advisor).not.toContainText('Testgeräte bereitstellen');
	await advisor.getByLabel('Bearbeitete anzeigen').check();
	await expect(advisor).toContainText('Testgeräte bereitstellen');
});

test('cloud finding needs a reason and reactivated values stay pending until confirmed', async ({ page }) => {
	await withQuestions(page, ['wlan.deployment.mode']);
	const meraki = page.getByLabel('Cisco Meraki WLAN', { exact: true });
	const allowed = page.locator('[data-question="management.cloud.allowed"]');
	const advisor = page.locator('.survey-advisor');
	await meraki.check();
	await allowed.getByLabel('Antwortstatus').selectOption('unknown');
	await saved(page);
	await expect(advisor.getByText('Konflikt', { exact: true })).toHaveCount(0);
	await allowed.getByText('Nein', { exact: true }).click();
	await advisor.getByText('Offen · Bewerten').click();
	await advisor.getByLabel('Bewertung').selectOption('accepted');
	await expect(advisor.getByText('Bewertung speichern')).toBeDisabled();
	await advisor.getByLabel(/Begründung/).fill('Ausnahme in Prüfung');
	await advisor.getByText('Bewertung speichern').click();
	await saved(page);
	await advisor.getByLabel('Bearbeitete anzeigen').check();
	await expect(advisor).toContainText('Ausnahme in Prüfung');
	await meraki.uncheck();
	await expect(allowed).toHaveCount(0);
	await meraki.check();
	await expect(allowed.getByText('Antwort bestätigen')).toBeVisible();
	await expect(advisor.getByText('Konflikt', { exact: true })).toHaveCount(0);
	await allowed.getByText('Antwort bestätigen').click();
	await expect(advisor.getByText('Offen · Bewerten')).toBeVisible();
	await expect(advisor).not.toContainText('Ausnahme in Prüfung');
	await advisor.getByLabel('Fachberater schliessen').click();
	await expect(advisor).toHaveCount(0);
	await page.getByText('Übersicht & Pendenzen').click();
	await expect(advisor).toContainText('1 offener Konflikt');
});

test('a merge picks up new project questions and keeps local edits', async ({ page, context }) => {
	await create(page, 'Zwei Tabs');
	const second = await context.newPage();
	await second.goto(page.url());
	await saved(second);
	await page.getByText('+ Eigene Frage', { exact: true }).click();
	await page.getByLabel('Fragetext', { exact: true }).fill('Neue Frage im anderen Tab?');
	await page.getByText('Frage hinzufügen', { exact: true }).click();
	await expect(page.getByText('Neue Frage im anderen Tab?', { exact: true })).toBeVisible();
	await workflow(second).fill('Lokale Änderung');
	await second.getByText('Änderungen vergleichen').click();
	await second.getByText('Eigene Änderungen übernehmen').click();
	await saved(second);
	await expect(second.getByText('Neue Frage im anderen Tab?', { exact: true })).toBeVisible();
	await expect(workflow(second)).toHaveValue('Lokale Änderung');
	await second.getByRole('button', { name: 'Projekt', exact: true }).click();
	await expect(second.getByLabel('Ziele · im Kundenbericht')).toBeVisible();
	await expect(second.getByLabel('Rahmenbedingungen · im Kundenbericht')).toBeVisible();
});

test('an obsolete review in flight does not block further answers', async ({ page }) => {
	await withQuestions(page, ['wlan.deployment.mode']);
	const meraki = page.getByLabel('Cisco Meraki WLAN', { exact: true });
	const advisor = page.locator('.survey-advisor');
	await meraki.check();
	await page.locator('[data-question="management.cloud.allowed"]').getByText('Nein', {exact:true}).click();
	await advisor.getByText('Offen · Bewerten').click();
	await advisor.getByLabel('Bewertung').selectOption('accepted');
	await advisor.getByLabel(/Begründung/).fill('Prüfung');
	await saved(page);
	let release!: () => void, arrived!: () => void;
	const gate = new Promise<void>(resolve => release = resolve);
	const sent = new Promise<void>(resolve => arrived = resolve);
	await page.route('**/api/m/survey/projects/*', async route => {
		const response = await route.fetch();
		arrived();
		await gate;
		await route.fulfill({ response });
	}, { times: 1 });
	await meraki.uncheck();
	await sent;
	await advisor.getByText('Bewertung speichern').click();
	release();
	await saved(page);
	await meraki.check();
	await saved(page);
	await page.reload();
	await expect(meraki).toBeChecked();
});
