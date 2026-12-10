import { describe, expect, it } from 'vitest';
import { stepChart } from './chart';

describe('stepChart', () => {
	it('draws steps from the baseline to the end and marks gaps', () => {
		const g = stepChart({
			start: '2026-01-01T10:00:00Z',
			end: '2026-01-01T11:00:00Z',
			total: 4,
			points: [
				['2026-01-01T10:00:00Z', 4],
				['2026-01-01T10:30:00Z', 0],
				['2026-01-01T10:45:00Z', 2]
			],
			gaps: [{ start: '2026-01-01T10:15:00Z', end: '2026-01-01T10:18:00Z' }]
		}, 100, 0, 40);
		expect(g.line).toBe('M0.0,0.0 H50.0 V40.0 H75.0 V20.0 H100.0');
		expect(g.last).toEqual({ x: 100, y: 20 });
		expect(g.gaps[0].x).toBeCloseTo(25);
		expect(g.gaps[0].width).toBeCloseTo(5);
	});
});
