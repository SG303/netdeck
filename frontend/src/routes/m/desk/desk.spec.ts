import { describe, expect, it } from 'vitest';
import { changedAt } from './format';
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
