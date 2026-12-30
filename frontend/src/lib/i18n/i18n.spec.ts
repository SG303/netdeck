import { afterEach, expect, it } from 'vitest';
import { ago, dayTime, size } from '#lib/format.ts';
import { ui } from '#lib/ui.svelte.ts';
import { KINDS } from '../../routes/m/desk/model';
import { phases, states } from '../../routes/m/survey/model';
import { de } from './de';
import { en } from './en';
import { locale, tr } from './index.svelte';
import { serverText } from './messages';

afterEach(() => void (ui.language = 'de'));

it('reads every text in the language of the moment', () => {
	expect(tr.common.save).toBe('Speichern');
	expect(states.closed).toBe('Abgeschlossen');
	ui.language = 'en';
	expect(tr.common.save).toBe('Save');
	expect(locale()).toBe('en-CH');
	// Tables that are built once must not keep the first language.
	expect(states.closed).toBe('Completed');
	expect(Object.entries(phases)[0]).toEqual(['interview', 'Interview']);
	expect(KINDS.map((kind) => kind.label)).toEqual(['Notes', 'Task notes', 'Daily notes']);
	const now = new Date(2026, 11, 10, 23, 18);
	expect(dayTime(new Date(2026, 11, 9, 8, 5).toISOString(), now)).toBe('yesterday 08:05');
	expect(ago(new Date(2026, 11, 10, 22, 18).toISOString(), now)).toBe('1 h ago');
	expect(size(4_300_000)).toBe('4.1 MB');
});

it('has no German text in English and no ß in German', () => {
	const texts = (value: unknown): string[] =>
		typeof value === 'string' ? [value] : typeof value === 'function' ? [String(value)] : Object.values(value as object).flatMap(texts);
	expect(texts(en).filter((text) => /[äöüÄÖÜß«»]|\b(und|nicht|der|die|das|ist|oder)\b/.test(text))).toEqual([]);
	expect(texts(de).filter((text) => text.includes('ß'))).toEqual([]);
	expect(texts(en).filter((text) => !text.trim())).toEqual([]);
});

it('translates messages of the server, also nested ones, and leaves the rest alone', () => {
	const invalid = 'Ungültig: keine gültige IP-Adresse 192.0.2.300';
	expect(serverText(invalid)).toBe(invalid);
	ui.language = 'en';
	expect(serverText(invalid)).toBe('Invalid: not a valid IP address 192.0.2.300');
	expect(serverText('Ungültig: Port 99999')).toBe('Invalid: port 99999');
	expect(serverText('SW-A · Erfassung ausstehend')).toBe('SW-A · Capture pending');
	expect(serverText('Bibliothek prüfen · Verweis fehlt · lan.x')).toBe('Check the library · Reference is missing · lan.x');
	expect(serverText('Something of a tool: 42')).toBe('Something of a tool: 42');
	expect(serverText('')).toBe('');
});

it('uses the singular for one', () => {
	expect(tr.survey.sitesRacksDevicesConnections(2, 1, 16, 1)).toBe('2 Standorte · 1 Rack · 16 Geräte · 1 Verbindung');
	ui.language = 'en';
	expect(tr.survey.sitesRacksDevicesConnections(2, 1, 16, 1)).toBe('2 sites · 1 rack · 16 devices · 1 connection');
	expect(tr.app.openTasks(1)).toBe('1 open task');
	expect(tr.app.openTasks(0)).toBe('0 open tasks');
});
