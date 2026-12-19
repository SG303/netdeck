import { describe, expect, it } from 'vitest';
import { addWorkingDays, changedAt, copyText, followUpLabel, isDue } from './format';
import { linkMarkdown } from './model';

describe('linkMarkdown', () => {
	it('links an entry by its id', () => {
		expect(linkMarkdown({ id: 'abc', title: 'Core-Wechsel Nord' })).toBe('[Core-Wechsel Nord](desk:abc)');
	});
	it('escapes brackets and backslashes in titles', () => {
		expect(linkMarkdown({ id: 'abc', title: 'Rack [A]\\B' })).toBe('[Rack \\[A\\]\\\\B](desk:abc)');
	});
});

describe('changedAt', () => {
	const now = new Date(2026, 11, 19, 15, 0);
	it('shows today, this year and earlier years differently', () => {
		expect(changedAt(new Date(2026, 11, 19, 13, 56).toISOString(), now)).toBe('Heute, 13:56');
		expect(changedAt(new Date(2026, 11, 15, 9, 7).toISOString(), now)).toBe('15.12., 09:07');
		expect(changedAt(new Date(2025, 0, 2, 9, 7).toISOString(), now)).toBe('02.01.2025');
	});
});

describe('working days and follow-ups', () => {
	it('skips weekends', () => {
		expect(addWorkingDays(new Date(2026, 11, 17), 3)).toBe('2026-12-22'); // Thursday
		expect(addWorkingDays(new Date(2026, 11, 19), 3)).toBe('2026-12-23'); // Saturday
	});
	it('marks today and earlier as due', () => {
		const now = new Date(2026, 11, 19, 8);
		expect(isDue('2026-12-19', now)).toBe(true);
		expect(isDue('2026-12-18', now)).toBe(true);
		expect(isDue('2026-12-20', now)).toBe(false);
		expect(isDue(null, now)).toBe(false);
		expect(followUpLabel('2026-12-18', now)).toBe('Gestern');
		expect(followUpLabel('2026-12-24', now)).toBe('24.12.');
	});
});

describe('copyText', () => {
	it('puts title, customer and ticket, a blank line and the Markdown', () => {
		expect(copyText('Core-Wechsel', 'Beispiel AG', 'CHA-1234', '# A\n- [ ] x\n')).toBe(
			'Core-Wechsel\nBeispiel AG · CHA-1234\n\n# A\n- [ ] x'
		);
		expect(copyText('Uplink prüfen', '', 'CHA-1')).toBe('Uplink prüfen\nCHA-1');
	});
});
