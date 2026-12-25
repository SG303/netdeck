import { describe, expect, it } from 'vitest';
import { defaultTitle, fileName, newId } from './model';

describe('sketch model', () => {
	it('names a new sketch after the local time', () => {
		expect(defaultTitle(new Date(2026, 0, 5, 7, 4))).toBe('Skizze 05.01.2026, 07:04');
	});

	it('makes file names that Windows accepts', () => {
		expect(fileName('Umbau: Core/Access?')).toBe('Umbau- Core-Access-');
		expect(fileName('Zürich ...')).toBe('Zürich');
		expect(fileName('  ')).toBe('Skizze');
	});

	it('creates version 4 UUIDs', () => {
		expect(newId()).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
	});
});
