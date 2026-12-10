import { describe, expect, it } from 'vitest';
import { backKey, byOutageStart, splitBack } from './session';
import type { Target } from './types';

function target(id: number, extra: Partial<Target>): Target {
	return {
		id,
		name: `t${id}`,
		address: `192.0.2.${id}`,
		port: null,
		method: 'ICMP',
		resolved_ip: null,
		state: 'up',
		state_since: null,
		baseline_state: 'up',
		baseline_at: null,
		is_new: false,
		group: 'back',
		down_since: null,
		back_since: null,
		downtime_s: 0,
		outages: 0,
		runtime: null,
		...extra
	};
}

describe('session grouping', () => {
	it('sorts missing targets by outage start so new outages append', () => {
		const list = [
			target(1, { down_since: '2026-01-01T10:10:00Z' }),
			target(2, { down_since: '2026-01-01T10:05:00Z' })
		].sort(byOutageStart);
		expect(list.map((t) => t.id)).toEqual([2, 1]);
	});

	it('collects returns the reader has not seen yet', () => {
		const a = target(1, { back_since: '2026-01-01T10:20:00Z' });
		const b = target(2, { back_since: '2026-01-01T10:30:00Z' });
		const never = target(3, {});
		const seen = new Set([backKey(a)!]);
		const { shown, fresh } = splitBack([a, b, never], seen);
		expect(shown.map((t) => t.id)).toEqual([1, 3]);
		expect(fresh.map((t) => t.id)).toEqual([2]);
	});

	it('treats a second return of the same target as new', () => {
		const first = target(1, { back_since: '2026-01-01T10:20:00Z' });
		const again = target(1, { back_since: '2026-01-01T10:50:00Z' });
		const { fresh } = splitBack([again], new Set([backKey(first)!]));
		expect(fresh).toHaveLength(1);
	});
});
