import { expect, test, type Page } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { BASE, Server } from './server';

const server = new Server();
test.beforeAll(() => server.start());
test.afterAll(() => server.close());
const a = 'a'.repeat(32), b = 'b'.repeat(32), rack = 'c'.repeat(32), other = 'd'.repeat(32), sw = 'e'.repeat(32);
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true });
const answer = (value: unknown) => ({ state: 'answered', value });
const paper = (page: Page) => page.locator('.survey-paper');

async function start(page: Page, name: string, changes: object) {
	await page.goto('/');
	await page.locator('a.lrow[href="/m/survey"]').click();
	await page.getByRole('link', { name: 'Neue Aufnahme' }).click();
	await page.getByLabel('Kunde', { exact: true }).fill('Beispiel');
	await page.getByLabel('Projektname').fill(name);
	await button(page, 'Aufnahme erstellen').click();
	await expect(button(page, 'Gespeichert')).toBeVisible();
	const url = '/api/m/survey/projects/' + new URL(page.url()).searchParams.get('project');
	const res = await page.request.patch(url, { headers: { Origin: BASE }, data: { revision: 1, ...changes } });
	expect(res.ok(), await res.text()).toBe(true);
	await page.reload();
	await expect(button(page, 'Gespeichert')).toBeVisible();
}

async function report(page: Page) {
	await button(page, 'Abschluss & Berichte').click();
	await button(page, 'Berichte').click();
	await expect(paper(page)).toBeVisible();
}

async function finish(page: Page) {
	await button(page, 'Abschliessen').click();
	const save = button(page, 'Version speichern');
	await expect(save).toBeDisabled();
	await page.getByLabel(/Ich habe die offenen Punkte/).check();
	await save.click();
	await expect(button(page, 'Wieder öffnen')).toBeVisible();
	await expect(paper(page)).toBeVisible();
}

async function pdf(page: Page) {
	await page.evaluate(() => { window.print = () => document.body.setAttribute('data-printed', 'true'); document.body.removeAttribute('data-printed'); });
	await button(page, 'PDF drucken').click();
	await expect(page.locator('body')).toHaveAttribute('data-printed', 'true');
	await page.emulateMedia({ media: 'print' });
	const buffer = await page.pdf({ preferCSSPageSize: true });
	await page.emulateMedia({ media: 'screen' });
	return execFileSync('uv', ['run', 'python', '-c',
		'from pypdf import PdfReader; import io,sys; pages=PdfReader(io.BytesIO(sys.stdin.buffer.read())).pages;print(sum(len(p.images) for p in pages)); print(" ".join(p.extract_text() for p in pages))'
	], { input: buffer, encoding: 'utf8' });
}

test('multi-site report, both clipboard formats, approved photo and two preserved versions', async ({ page, context }) => {
	await context.grantPermissions(['clipboard-read', 'clipboard-write']);
	const errors: string[] = [];
	page.on('pageerror', e => errors.push(e.message));
	await start(page, 'Mehrere Standorte', {
		fields: { notes: 'PRIVATE_NOTE' }, sites: { [a]: 'Nord', [b]: 'Süd' },
		objects: {
			[rack]: { site: a, kind: 'rack', name: 'RN' }, [other]: { site: b, kind: 'rack', name: 'RS' },
			[sw]: { site: a, kind: 'link', name: 'L01', details: { a: rack, b: other, optic_a: 'SX', optic_b: 'SX' } }
		},
		answers: {
			'project:general.business.process': answer('WEST_PUBLIC'), [a + ':general.business.process']: answer('EAST_PUBLIC'),
			'project:general.brief.goal': { ...answer('Test <img src=x> & Übergabe'), comment: 'PRIVATE_COMMENT' }
		}
	});
	await button(page, 'Fotos · 0').click();
	await page.locator('dialog input[type=file]').setInputFiles(['static/icons/icon-192.png', 'static/icons/icon-512.png']);
	const captions = page.getByLabel('Bildlegende');
	await expect(captions).toHaveCount(2);
	await captions.first().fill('FRONT');
	await page.getByLabel('Bild und Legende für Kunden freigeben').first().check();
	await captions.last().fill('PRIVATE_PHOTO');
	await button(page, 'Schliessen').click();
	await button(page, 'Abschluss & Berichte').click();
	await expect(page.getByText('Abschlussprüfung', { exact: true })).toBeVisible();
	await button(page, 'Berichte').click();
	await expect(paper(page)).toContainText('EAST_PUBLIC');
	await expect(paper(page)).toContainText('WEST_PUBLIC');
	await expect(paper(page)).not.toContainText('PRIVATE');
	await button(page, 'Auswahl kopieren').click();
	await expect(page.getByText('Bestandesaufnahme kopiert', { exact: true })).toBeVisible();
	const html = await page.evaluate(async () => await (await (await navigator.clipboard.read())[0].getType('text/html')).text());
	expect(html).toContain('<table');
	expect(html).toContain('&lt;img src=x&gt;');
	expect(html).not.toMatch(/PRIVATE|<img|\/photos\//);
	await page.getByLabel('Kopierformat').selectOption({ label: 'Nur Text' });
	await button(page, 'Fragen und Antworten kopieren').click();
	await expect(page.getByText('Fragen und Antworten kopiert', { exact: true })).toBeVisible();
	const text = await page.evaluate(() => navigator.clipboard.readText());
	expect(text).toContain('WEST_PUBLIC');
	expect(text).not.toMatch(/PRIVATE|Übersicht|<table/);
	const output = await pdf(page);
	expect(output).toContain('FRONT');
	expect(output).toMatch(/^1\n/);
	expect(output).not.toMatch(/PRIVATE|Abschliessen|Kopieren/);
	await button(page, 'Prüfung').click();
	await finish(page);
	await button(page, 'Wieder öffnen').click();
	await button(page, 'Bearbeitung starten').click();
	await page.getByRole('textbox', { name: /Was macht Ihr Unternehmen/ }).fill('SECOND');
	await button(page, 'Abschluss & Berichte').click();
	await finish(page);
	await expect(paper(page)).toContainText('SECOND');
	await button(page, 'Versionen · 2').click();
	await button(page, 'Bericht ansehen').last().click();
	await expect(paper(page)).toContainText('Version 1');
	await expect(paper(page)).not.toContainText('SECOND');
	await expect(paper(page).locator('img')).toHaveCount(1);
	expect(errors).toEqual([]);
});

test('NAC quantities and explicit customer requests stay separate from internal tasks', async ({ page }) => {
	const task = { question: 'nac.cert.pki', context: 'project', description: 'PKI_PUBLIC', owner: 'customer', approved: true };
	await start(page, 'NAC', {
		fields: { scope: { topics: [], depth: 'compact', include: ['nac.strategy.target', 'nac.strategy.population'] }, plan: { population: 'answers' } },
		answers: { 'project:nac.strategy.target': answer(['tls']), 'project:nac.cert.pki': { state: 'unknown' }, 'project:nac.strategy.population': answer([{ field_1: 'WLAN', field_2: '17' }, { field_1: 'LAN', field_2: '25' }]) },
		tasks: { [a]: task, [b]: { ...task, owner: 'internal', description: 'PRIVATE_CHECK' } }
	});
	await button(page, 'Abschluss & Berichte').click();
	await expect(page.locator('aside .fact').filter({ hasText: 'Netzwerkzugang' })).toContainText('Unzureichend');
	await button(page, 'Berichte').click();
	await expect(paper(page).locator('tr').filter({ hasText: 'NAC-Endgeräte' })).toContainText('42');
	await expect(paper(page)).not.toContainText('Lizenzen');
	await page.getByLabel(/Kundenanfragen ·/).check();
	const output = await pdf(page);
	expect(output).toContain('PKI_PUBLIC');
	expect(output).not.toMatch(/PRIVATE_CHECK|NAC-Endgeräte/);
	const download = page.waitForEvent('download');
	await button(page, 'Kundenanfragen als Excel').click();
	const path = await (await download).path();
	const values = execFileSync('uv', ['run', 'python', '-c', 'from openpyxl import load_workbook;import sys;print(list(load_workbook(open(sys.argv[1],"rb")).worksheets[-1].values))', path], { encoding: 'utf8' });
	expect(values).toContain('PKI_PUBLIC');
	expect(values).not.toContain('PRIVATE_CHECK');
});

test('WLAN scanner follow-ups leave all exports while inactive or unconfirmed', async ({ page }) => {
	await start(page, 'Lager', {
		fields: { scope: { topics: [], depth: 'compact', include: ['site.layout.usage', 'wlan.clients.handheld_scanners'] } },
		answers: {
			'project:site.layout.usage': answer(['warehouse']), 'project:wlan.clients.handheld_scanners': answer(true),
			'project:wlan.roaming.requirements': answer([{ field_1: 'SCANNER_PUBLIC' }])
		}
	});
	const scanner = page.locator('[data-question="wlan.clients.handheld_scanners"]');
	await report(page);
	await expect(paper(page)).toContainText('SCANNER_PUBLIC');
	for (const choice of ['Nein', 'Ja']) {
		await button(page, 'Zur Erfassung').click();
		await scanner.getByText(choice, { exact: true }).click();
		await report(page);
		await expect(paper(page)).not.toContainText('SCANNER_PUBLIC');
	}
	await button(page, 'Zur Erfassung').click();
	await button(page, 'Antwort bestätigen').click();
	await report(page);
	await expect(paper(page)).toContainText('SCANNER_PUBLIC');
});

test('compact switch expansion remains editable after restart and closes without a rack', async ({ page }) => {
	await start(page, 'Ein Switch', { fields: { scope: { topics: [], depth: 'compact', include: ['general.brief.goal'] } }, sites: { [a]: 'West' }, objects: { [sw]: { name: 'SWEX', site: a, kind: 'switch' } } });
	await page.locator('[data-question="general.brief.goal"] textarea').first().fill('Erweitern');
	await expect(button(page, 'Gespeichert')).toBeVisible();
	await page.reload();
	await expect(page.locator('[data-question="general.brief.goal"] textarea').first()).toHaveValue('Erweitern');
	await button(page, 'Abschluss & Berichte').click();
	await button(page, 'Abschliessen').click();
	await button(page, 'Version speichern').click();
	await expect(paper(page)).toContainText('SWEX');
});

test('LAN lifecycle shows power shortage, preserves counts after a split and changes only one reserve', async ({ page }) => {
	const details = { demand: 40, capacity: 48, poe_source: 'manual', poe_demand: 210, budget: 180 };
	await start(page, 'Lifecycle', {
		fields: { scope: { depth: 'compact', topics: ['lan.ports', 'wlan.coverage'], overrides: { 'lan.ports': 'detailed' } }, position: { inventory: true, context: sw } },
		sites: { [a]: 'Zentrale' }, objects: {
			[rack]: { name: 'Rack A', site: a, kind: 'rack', details }, [other]: { name: 'Rack B', site: a, kind: 'rack', details },
			[sw]: { name: 'Stack', site: a, kind: 'switch', rack, quantity: 2 }
		}
	});
	await button(page, 'Gruppe aufteilen').click();
	await button(page, 'Aufteilen').click();
	await button(page, '‹ Rack A').click();
	await button(page, 'Bearbeiten').click();
	await page.getByLabel('Reserve Ports (%)', { exact: true }).fill('30');
	await button(page, 'Speichern').click();
	await button(page, 'Abschluss & Berichte').click();
	await page.getByText('Offene Konflikte', { exact: false }).first().click();
	await expect(page.locator('.review')).toContainText('252 W benötigt');
	await button(page, 'Berichte').click();
	const ports = paper(page).locator('tr').filter({ hasText: 'Access-Ports' });
	await expect(ports.filter({ hasText: 'Rack A' }).locator('td').nth(5)).toHaveText('52');
	await expect(ports.filter({ hasText: 'Rack B' }).locator('td').nth(5)).toHaveText('48');
	await expect(paper(page).locator('tr').filter({ hasText: 'Stack' })).toHaveCount(2);
	await expect(paper(page).locator('tr').filter({ hasText: 'ProjektGeräte' }).locator('td').nth(5)).toHaveText('2');
});
