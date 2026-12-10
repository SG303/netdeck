import { describe, expect, it } from 'vitest';
import { ago, clock, dayTime, duration, size } from './format';

const now = new Date(2026, 11, 10, 23, 18);

describe('format', () => {
	it('shows clock times today and dates on other days', () => {
		expect(clock(new Date(2026, 11, 10, 22, 7).toISOString(), now)).toBe('22:07');
		expect(clock(new Date(2026, 11, 3, 21, 5).toISOString(), now)).toBe('03.12. 21:05');
	});

	it('names today and yesterday', () => {
		expect(dayTime(new Date(2026, 11, 10, 8, 12).toISOString(), now)).toBe('heute 08:12');
		expect(dayTime(new Date(2026, 11, 9, 8, 5).toISOString(), now)).toBe('gestern 08:05');
		expect(dayTime(new Date(2026, 11, 7, 21, 40).toISOString(), now)).toBe('07.12.2026 21:40');
	});

	it('formats durations like the mockups', () => {
		expect(duration(42)).toBe('42 s');
		expect(duration(71 * 60)).toBe('71 min');
		expect(duration(118 * 60)).toBe('1 h 58 min');
		expect(duration(7200)).toBe('2 h');
	});

	it('formats relative times and sizes', () => {
		expect(ago(new Date(2026, 11, 10, 23, 17).toISOString(), now)).toBe('vor 1 min');
		expect(ago(new Date(2026, 11, 10, 23, 17, 50).toISOString(), now)).toBe('jetzt');
		expect(size(4.1 * 1024 * 1024)).toBe('4,1 MB');
	});
});
