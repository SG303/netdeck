import { expect, test, type Page } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { BASE, Server } from './server';

const server = new Server();
test.beforeAll(async () => server.start());
test.afterAll(async () => server.close());

const plain = '0011.2233.4401\n00:11:22:33:44:02\n0011-2233-4403\n001122334404';
const table = 'RAW_SENTINEL#\n10 0011.2233.4401 STATIC Gi1\n20 0011.2233.4402 dynamic Gi2\n30 0011.2233.4403 dynamic Gi3';

async function fill(page: Page) {
	await page.getByLabel('MAC-Tabelle Vorher').fill(plain);
	await page.getByLabel('MAC-Tabelle Nachher').fill(table);
	await page.getByRole('button', { name: 'Vergleichen', exact: true }).click();
	await expect(page.getByRole('button', { name: 'Vorhanden · 3' })).toBeVisible();
	await expect(page.getByRole('button', { name: 'Fehlend · 1' })).toBeVisible();
}

async function pdf(page: Page) {
	await page.evaluate(() => { window.print = () => {}; });
	await page.getByText('PDF drucken').click();
	await page.locator('.mac-print').waitFor({state: 'attached'});
	await page.emulateMedia({media: 'print'});
	await expect(page.locator('.mac-print')).toBeVisible();
	const buffer = await page.pdf({preferCSSPageSize: true});
	const text = execFileSync('uv', ['run','python','-c',
		'from pypdf import PdfReader; import io,sys; print(" ".join(p.extract_text() for p in PdfReader(io.BytesIO(sys.stdin.buffer.read())).pages))'
	], {input: buffer, encoding: 'utf8'});
	await page.evaluate(() => window.dispatchEvent(new Event('afterprint')));
	await page.emulateMedia({media: 'screen'});
	expect(text).toContain('MAC-Abgleich');
	expect(text).toContain('Erfassungen');
	expect(text).not.toMatch(/RAW_SENTINEL|PRIVATE/);
	return text;
}

test('quick comparison, neutral exports, reset and explicit conversion', async ({page}) => {
	const issues: string[] = [];
	await page.route('**/*', route => {
		if (route.request().url().startsWith(BASE)) return route.continue();
		issues.push(route.request().url());
		return route.abort();
	});
	page.on('pageerror', err => issues.push(err.message));
	page.on('console', msg => { if (/Content Security Policy/.test(msg.text())) issues.push(msg.text()); });
	await page.goto('/');
	await page.locator('a.lrow').filter({hasText:'MAC-Abgleich'}).click();
	await fill(page);
	expect(await pdf(page)).toContain('Verlauf');
	const download = page.waitForEvent('download');
	await page.getByText('Excel exportieren').click();
	expect((await download).suggestedFilename()).toBe('netdeck-mac.xlsx');
	await page.getByText('Zurücksetzen').click();
	await expect(page.getByLabel('MAC-Tabelle Nachher')).toHaveValue('');
	await page.reload();
	await expect(page.getByLabel('MAC-Tabelle Nachher')).toHaveValue('');
	expect(await page.evaluate(() => JSON.stringify([localStorage,sessionStorage]))).not.toMatch(/4401|RAW_SENTINEL/);
	expect(await (await page.request.get('/api/m/mac/plans')).json()).toEqual([]);
	await fill(page);
	await page.getByText('Als Migration speichern').click();
	await page.getByLabel('Projektname').fill('Umbau');
	await page.getByText('Migration speichern',{exact:true}).click();
	await expect(page.getByRole('heading',{name:'Umbau'})).toBeVisible();
	await page.reload();
	await expect(page.getByRole('button', { name: 'Vorhanden · 3' })).toBeVisible();
	expect(issues).toEqual([]);
});

test('plan, confirmed uplinks, ARP, batch review, closure and customer PDF', async ({page}) => {
	await page.goto('/settings');
	await page.getByRole('radio',{name:'Hell'}).click();
	await page.getByLabel('Firma',{exact:true}).fill('Example AG');
	await page.getByText('Berichtsvorlage speichern').click();
	await expect(page.getByText('Berichtsvorlage gespeichert')).toBeVisible();
	await page.goto('/m/mac?plan=list');
	await page.getByText('Neue Migration',{exact:true}).click();
	await page.getByLabel('Projektname').fill('Stack');
	await page.getByLabel('Interne Notizen').fill('PRIVATE');
	await page.getByText('Migration speichern',{exact:true}).click();
	await page.getByLabel('Switch-Name').fill('Alt');
	await page.getByText('Switch hinzufügen').click();
	await page.getByText('MAC-Adressen erfassen', {exact: true}).click();
	await page.getByLabel('MAC-Tabelle Vorher').fill(table);
	await page.getByText('ARP, LLDP und Importoptionen').click();
	await expect(page.getByLabel(/Erfassungszeitpunkt/)).toBeVisible();
	await page.getByLabel('ARP-Tabelle').fill('192.0.2.1 0011.2233.4401\n192.0.2.2 0011.2233.4402');
	await page.getByLabel('LLDP-Nachbarn').fill('Gi3 core B\nGi2 switch B');
	await page.getByRole('checkbox',{name:/Gi2/}).uncheck();
	await page.getByLabel('Auslassungen und Portauswahl bestätigen').check();
	await page.getByText('Daten speichern').click();
	await expect(page.getByRole('dialog')).toHaveCount(0);
	await page.getByLabel('Switch-Name').fill('Neu');
	await page.getByLabel('Seite',{exact:true}).selectOption({label:'Nachher'});
	await page.getByText('Switch hinzufügen').click();
	await page.getByRole('row').filter({hasText:'Neu'}).getByText('MAC-Adressen erfassen', {exact: true}).click();
	await page.getByLabel('MAC-Tabelle Nachher').fill('99 0011.2233.4401 dynamic Gi1');
	await page.getByText('Daten speichern').click();
	await expect(page.getByRole('dialog')).toHaveCount(0);
	await expect(page.getByText('Erfassungsverlauf · 2 Erfassungen')).toBeVisible();
	await expect(page.getByText('Etappe 1 auswerten')).toHaveCount(0);
	await expect(page.getByText('2 ungeklärt')).toBeVisible();
	await page.getByRole('checkbox',{name:/Auswählen .*01/}).check();
	await page.getByText('Ping-Sitzung erstellen (1)').click();
	await expect(page.getByLabel('IP-Adressen')).toHaveValue('192.0.2.1');
	await page.getByText('Überwachung starten').click();
	await expect(page.getByText(/Ping-Sitzung öffnen/)).toBeVisible();
	await page.getByLabel('Alle Treffer auswählen').check();
	await page.getByText('Auswahl bearbeiten').click();
	await page.getByLabel('Protokollkommentar').fill('PUBLIC');
	await page.getByLabel('Interne Notiz',{exact:true}).fill('PRIVATE');
	await page.getByText('Übernehmen').click();
	await expect(page.getByText('PUBLIC')).toHaveCount(2);
	await page.getByText('Abschliessen',{exact:true}).click();
	const closing = page.getByRole('dialog',{name:'Migration abschliessen?'});
	await expect(closing).toContainText('Der Stand wird eingefroren.');
	await closing.getByRole('button',{name:'Abbrechen'}).click();
	await expect(page.getByText('Wieder öffnen')).toHaveCount(0);
	await page.getByText('Abschliessen',{exact:true}).click();
	await closing.getByRole('button',{name:'Abschliessen'}).click();
	await expect(page.getByText('Wieder öffnen')).toBeVisible();
	await page.getByLabel('PDF mit technischem Anhang').uncheck();
	const text = await pdf(page);
	expect(text).toContain('PUBLIC');
	expect(text).toContain('Example AG');
	expect(text).not.toContain('Verlauf');
	await page.reload();
	await expect(page.getByText('Wieder öffnen')).toBeVisible();
	await page.getByText('Wieder öffnen').click();
	await page.getByRole('dialog',{name:'Migration wieder öffnen?'}).getByRole('button',{name:'Wieder öffnen'}).click();
	await page.getByText('MAC-Adressen erfassen', {exact: true}).first().click();
	await page.getByLabel('MAC-Tabelle Vorher').fill(table);
	await expect(page.getByRole('checkbox',{name:/Gi3/})).toBeChecked();
	await expect(page.getByRole('checkbox',{name:/Gi2/})).not.toBeChecked();
});

test('capture Nachher on a Vorher switch, correct or discard captures and filter by switch', async ({page}) => {
	await page.goto('/m/mac?plan=new');
	await page.getByLabel('Projektname').fill('Etagen');
	await page.getByText('Migration speichern',{exact:true}).click();
	await expect(page.getByText('Etappe',{exact:true})).toHaveCount(0);
	for (const [name, raw] of [['SW-A', '10 0011.2233.4401 dynamic Gi1'], ['SW-B', '10 0011.2233.4402 dynamic Gi1']]) {
		await page.getByLabel('Switch-Name').fill(name);
		await page.getByText('Switch hinzufügen').click();
		await page.getByRole('row').filter({hasText:name}).getByText('MAC-Adressen erfassen', {exact: true}).click();
		await page.getByLabel('MAC-Tabelle Vorher').fill(raw);
		await page.getByText('Daten speichern').click();
		await expect(page.getByRole('dialog')).toHaveCount(0);
	}
	await page.getByRole('row').filter({hasText:'SW-A'}).getByText('Vergleich MAC-Adressen erfassen').click();
	await expect(page.getByRole('dialog', {name: 'MAC-Adressen erfassen · SW-A'})).toBeVisible();
	await page.getByLabel('MAC-Tabelle Nachher').fill('20 0011.2233.4401 dynamic Gi1');
	await page.getByText('Daten speichern').click();
	const after = page.getByRole('row').filter({hasText: /^SW-A\s+Nachher/});
	await expect(after).toBeVisible();
	await expect(page.getByRole('button', { name: 'Anderes VLAN · 1' })).toBeVisible();

	await after.getByText('1 anzeigen').click();
	await page.getByRole('button', {name: 'Rohdaten anzeigen'}).click();
	await expect(page.locator('pre.raw')).toHaveText('20 0011.2233.4401 dynamic Gi1');
	await page.getByRole('button', {name: 'Korrigieren'}).click();
	await expect(page.getByLabel('MAC-Tabelle Nachher')).toHaveValue('20 0011.2233.4401 dynamic Gi1');
	await page.getByLabel('MAC-Tabelle Nachher').fill('10 0011.2233.4401 dynamic Gi1');
	await page.getByText('Daten speichern').click();
	await expect(page.getByRole('button', { name: 'Korrekt · 1' })).toBeVisible();
	await expect(page.getByText('1 anzeigen · 1 verworfen')).toBeVisible();

	await after.getByText('1 anzeigen').click();
	await page.getByRole('button', {name: 'Wiederherstellen'}).click();
	await expect(page.getByRole('dialog').getByText('Verworfen', {exact: true})).toHaveCount(0);
	await page.getByRole('button', {name: 'Verwerfen'}).last().click();
	await expect(page.getByRole('dialog').getByText('Verworfen', {exact: true})).toHaveCount(1);
	await page.getByRole('button', {name: 'Schliessen', exact: true}).click();
	await expect(page.getByRole('button', { name: 'Korrekt · 1' })).toBeVisible();

	await expect(page.getByRole('button', { name: 'Alle · 2' })).toBeVisible();
	await page.getByText('Alle Switches').click();
	await page.getByRole('group', {name: 'Switches filtern'}).getByLabel('SW-B').check();
	await expect(page.getByRole('button', { name: 'Alle · 1' })).toBeVisible();
	await expect(page.getByText('00:11:22:33:44:02')).toBeVisible();
	await expect(page.getByText('00:11:22:33:44:01')).toHaveCount(0);
	await page.getByRole('heading', {name: 'Vergleichsergebnisse'}).click();
	await expect(page.getByRole('group', {name: 'Switches filtern'})).toBeHidden();
});

test('search a large comparison, then print a multi-page appendix', async ({page}) => {
	await page.goto('/m/mac');
	const old = page.getByLabel('MAC-Tabelle Vorher');
	const current = page.getByLabel('MAC-Tabelle Nachher');
	const rows = Array.from({length: 50000}, (_,i) => '020000' + i.toString(16).padStart(6,'0'));
	for (const size of [50000,150]) {
		const content = rows.slice(0,size).join('\n');
		for (const field of [old,current]) {
			if (size === 50000) {
				await field.evaluate((element, text) => {
					const clipboardData = new DataTransfer();
					clipboardData.setData('text/plain', text);
					element.dispatchEvent(new ClipboardEvent('paste', {clipboardData, bubbles:true, cancelable:true}));
				}, content);
			} else await field.fill(content);
		}
		await page.getByRole('button',{name:'Vergleichen',exact:true}).click();
		await expect(page.getByText('Alle · ' + size,{exact:true})).toBeVisible({timeout:30000});
		if (size === 50000) {
			await page.getByLabel('Einträge suchen').fill('C3:4F');
			await expect(page.getByText('02:00:00:00:C3:4F',{exact:true})).toBeVisible();
			await page.getByText('Zurücksetzen').click();
		} else {
			const text = (await pdf(page)).replace(/\s/g,'');
			expect(text).toContain('02:00:00:00:00:00');
			expect(text).toContain('02:00:00:00:00:95');
			expect(text.match(/02:00:00:00:/g)).toHaveLength(300);
		}
	}
});
