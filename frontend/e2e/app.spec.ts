import { expect, test, type Page } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { createServer, type Server as TcpServer } from 'node:net';
import { rmSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { BASE, Server } from './server';

test.describe.configure({ mode: 'serial' });

const server = new Server();
const ROOT = resolve(import.meta.dirname, '..', '..');

test.beforeAll(async () => server.start());
test.afterAll(async () => server.close());

/** Collects CSP violations from the page and its frames. */
async function watchCsp(page: Page): Promise<string[]> {
	const violations: string[] = [];
	page.on('console', (msg) => {
		if (msg.text().includes('Content Security Policy')) violations.push(msg.text());
	});
	await page.addInitScript(() => {
		document.addEventListener('securitypolicyviolation', (e) => {
			console.error(`Content Security Policy violation: ${e.violatedDirective} ${e.blockedURI}`);
		});
	});
	return violations;
}

function listen(port = 0): Promise<TcpServer> {
	return new Promise((ok, fail) => {
		const tcp = createServer((socket) => socket.destroy());
		tcp.once('error', fail);
		tcp.listen(port, '127.0.0.1', () => ok(tcp));
	});
}

function close(tcp: TcpServer): Promise<void> {
	return new Promise((ok) => tcp.close(() => ok()));
}

test('start page lists exactly the six tools without CSP violations', async ({ page }) => {
	const violations = await watchCsp(page);
	await page.goto('/');
	const tools = page.locator('section', { hasText: 'Werkzeuge' }).locator('a.lrow');
	await expect(tools).toHaveCount(6);
	await expect(tools.nth(0)).toContainText('Desk');
	await expect(tools.nth(1)).toContainText('Ping-Monitor');
	await expect(tools.nth(2)).toContainText('Bandbreitenrechner');
	await expect(tools.nth(3)).toContainText('MAC-Abgleich');
	await expect(tools.nth(4)).toContainText('Bestandesaufnahme');
	await expect(tools.nth(5)).toContainText('Skizzen');
	await page.goto('/settings');
	await expect(page.getByRole('heading', { name: 'Einstellungen' })).toBeVisible();
	expect(violations).toEqual([]);
});

test('the bandwidth calculator loads inside the shell', async ({ page }) => {
	const violations = await watchCsp(page);
	await page.goto('/settings');
	await expect(page.getByRole('navigation').or(page.getByLabel('Navigation')).getByRole('link', { name: /Bandbreitenrechner/ })).toBeVisible();
	await page.getByRole('radio', { name: 'Dunkel' }).click();
	await page.keyboard.press('Alt+4');
	await expect(page).toHaveURL(/\/embed\/bandwidth$/);
	const frame = page.frameLocator('iframe[title="Bandbreitenrechner"]');
	await expect(page.locator('iframe')).toHaveAttribute('data-netdeck', 'dark');
	await expect(frame.locator('html')).toHaveAttribute('lang', 'de-CH');
	await expect(frame.locator('html')).toHaveCSS('color-scheme', 'dark');
	await expect(frame.locator('#wired-mix .peak-value').first()).toHaveText('20 Mbit/s');
	await expect(frame.getByRole('tab', { name: 'WLAN' })).toBeVisible();
	await frame.getByRole('tab', { name: 'WLAN' }).click();
	await expect(frame.locator('#wlan-radios select[name="profile"]')).toBeVisible();
	await expect(frame.locator('#wlan-aps')).toHaveText('1 AP');

	const popup = page.waitForEvent('popup');
	await page.getByRole('link', { name: 'In eigenem Fenster öffnen' }).click();
	const standalone = await popup;
	await expect(standalone.getByRole('heading', { name: 'Network Bandwidth Calculator' })).toBeVisible();
	await standalone.close();

	await page.setViewportSize({ width: 390, height: 820 });
	await expect(page.getByRole('button', { name: 'Seitenleiste umschalten' })).toBeHidden();
	await expect.poll(() => page.locator('iframe').evaluate((el) => el.clientWidth)).toBeGreaterThan(320);
	await page.setViewportSize({ width: 1280, height: 800 });
	await expect(page.getByRole('button', { name: 'Seitenleiste umschalten' })).toBeVisible();
	expect(violations).toEqual([]);
});

test('ping monitor: baseline, missing, back, export and restart gap', async ({ page }) => {
	test.setTimeout(120_000);
	const violations = await watchCsp(page);
	let tcp = await listen();
	const port = (tcp.address() as { port: number }).port;

	await page.goto('/m/ping/new');
	await page.getByLabel('Name der Sitzung').fill('E2E Migration');
	await page.getByLabel('Kunde und Standort').fill('Beispiel AG');
	await page
		.locator('#paste-targets')
		.fill(`127.0.0.1 Loopback\n192.0.2.1 TEST-NET\n127.0.0.1 Dienst ${port}\n192.0.2.300 Kaputt`);
	const create = page.getByRole('button', { name: /Sitzung mit 3 Zielen erstellen, 1 Zeile auslassen/ });
	await expect(create).toBeEnabled();
	await expect(page.getByText('Ungültig: keine gültige IP-Adresse 192.0.2.300')).toBeVisible();
	await create.click();

	await expect(page).toHaveURL(/\/m\/ping\/\d+$/);
	const baseline = page.getByRole('button', { name: 'Ausgangslage festhalten' });
	await expect(baseline).toBeEnabled({ timeout: 15_000 });
	await baseline.click();

	const groups = page.locator('.list');
	await expect(page.getByRole('button', { name: /Schon vorher nicht erreichbar 1/ })).toBeVisible();
	await expect(page.getByRole('button', { name: /Wieder da 2/ })).toBeVisible();

	await close(tcp);
	const missingRow = groups.locator('.row', { hasText: 'Dienst' }).filter({ hasText: 'weg seit' });
	await expect(missingRow).toBeVisible({ timeout: 15_000 });
	await expect(page.getByRole('button', { name: /Fehlt noch 1/ })).toBeVisible();
	await expect(page).toHaveTitle(/^\(1\) E2E Migration/);

	tcp = await listen(port);
	await expect(page.getByRole('button', { name: /1 neuer Eintrag anzeigen/ })).toBeVisible({ timeout: 15_000 });
	await page.getByRole('button', { name: /1 neuer Eintrag anzeigen/ }).click();
	await expect(groups.locator('.row', { hasText: 'Dienst' })).toContainText(/zurück \d\d:\d\d/);
	await expect(page.getByRole('button', { name: /Fehlt noch 0/ })).toBeVisible();

	const downloadPromise = page.waitForEvent('download');
	await page.getByRole('button', { name: 'Protokoll exportieren' }).click();
	const download = await downloadPromise;
	const file = resolve(server.dataDir, 'export.xlsx');
	await download.saveAs(file);
	const sheets = execFileSync(
		'uv',
		['run', '--project', ROOT, 'python', '-c', 'import sys, openpyxl; print(openpyxl.load_workbook(sys.argv[1]).sheetnames)', file],
		{ cwd: ROOT, encoding: 'utf-8' }
	);
	expect(sheets.trim()).toBe("['Übersicht', 'Ziele', 'Ereignisse']");

	// Restart: the server is down for a few seconds, then the session resumes
	// and the downtime shows as an "unknown" gap.
	await server.stop();
	await expect(page.getByRole('heading', { name: 'netdeck läuft nicht' })).toBeVisible({ timeout: 15_000 });
	await server.start();
	await page.reload();
	await expect(page.locator('.gaprow', { hasText: 'nicht gemessen, netdeck lief nicht' })).toBeVisible();
	await expect(page.getByText('Überwachung läuft')).toBeVisible();

	await close(tcp);
	expect(violations).toEqual([]);
});

test('agent access shows its key once and can be turned off', async ({ page }) => {
	const violations = await watchCsp(page);
	const tools = (authorization: string) =>
		fetch(`${BASE}/mcp`, {
			method: 'POST',
			headers: {
				'Content-Type': 'application/json',
				Accept: 'application/json, text/event-stream',
				Authorization: authorization
			},
			body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'tools/list', params: {} })
		});
	await page.goto('/settings');
	const access = page.getByRole('switch', { name: 'Zugriff für KI-Agenten' });
	await expect(access).not.toBeChecked();
	await access.click();
	const key = await page.getByText(/^Bearer /).innerText();
	expect((await tools(key)).status).toBe(200);
	const names = async (authorization: string) => JSON.stringify(await (await tools(authorization)).json());
	const write = page.getByRole('switch', { name: 'Darf schreiben' });
	await expect(write).not.toBeChecked();
	expect(await names(key)).not.toContain('desk_create');
	await write.click();
	await expect(page.getByText('Agenten dürfen schreiben')).toBeVisible();
	expect(await names(key)).toContain('desk_create');

	await page.reload();
	await expect(write).toBeChecked();
	await expect(access).toBeChecked();
	await expect(page.getByText(/^Bearer /)).toHaveCount(0);
	await page.getByRole('button', { name: 'Neuer Schlüssel…' }).click();
	await page.getByRole('button', { name: 'Schlüssel erstellen' }).click();
	const next = await page.getByText(/^Bearer /).innerText();
	expect((await tools(key)).status).toBe(401);
	expect((await tools(next)).status).toBe(200);
	await expect(write).not.toBeChecked();

	await access.click();
	await expect(page.getByText('Adresse', { exact: true })).toHaveCount(0);
	expect((await tools(next)).status).toBe(404);
	expect(violations).toEqual([]);
});

test('a failed backup shows on the start page and in the settings until one works', async ({ page }) => {
	const usb = join(server.dataDir, 'usb');
	await page.goto('/settings');
	await page.getByRole('textbox', { name: 'Zweiter Sicherungsort' }).fill(usb);
	await page.getByRole('button', { name: 'Übernehmen' }).click();
	await expect(page.getByText('Noch keine Kopie an diesem Ort.')).toBeVisible();
	await page.getByRole('button', { name: 'Jetzt sichern' }).click();
	await expect(page.getByText('Zuletzt kopiert heute')).toBeVisible();
	await expect(page.getByText('Erfolgreich und geprüft')).toBeVisible();

	rmSync(usb, { recursive: true });
	writeFileSync(usb, 'unplugged');
	await page.getByRole('button', { name: 'Jetzt sichern' }).click();
	await expect(page.getByText('Sicherung erstellt, zweiter Ort fehlgeschlagen')).toBeVisible();
	await expect(page.getByText('Kopie fehlgeschlagen heute')).toBeVisible();
	await page.goto('/');
	await page.getByRole('link', { name: 'Einstellungen öffnen' }).click();
	await expect(page.getByRole('heading', { name: 'Sicherungen' })).toBeInViewport();

	rmSync(usb);
	await page.getByRole('button', { name: 'Jetzt sichern' }).click();
	await expect(page.getByText('Kopie fehlgeschlagen heute')).toHaveCount(0);
	await page.goto('/');
	await expect(page.getByText('Letzte Sicherung')).toBeVisible();
	await expect(page.getByRole('link', { name: 'Einstellungen öffnen' })).toHaveCount(0);
});
