// Grouping and ordering of a session's targets for the overview.
import type { Target } from './types';

export const SHOW_FIRST = 20;

export function byOutageStart(a: Target, b: Target): number {
	return (a.down_since ?? '').localeCompare(b.down_since ?? '') || a.id - b.id;
}

export function newestBackFirst(a: Target, b: Target): number {
	// Targets that never went down have no return time and go last.
	return (b.back_since ?? '').localeCompare(a.back_since ?? '') || a.id - b.id;
}

/** Key of one return; a target that comes back again counts as a new entry. */
export function backKey(t: Target): string | null {
	return t.back_since ? `${t.id}@${t.back_since}` : null;
}

/**
 * Split "Wieder da" into the entries shown and the ones that arrived after the
 * reader started looking (collected behind "N neue Einträge anzeigen"), so
 * nothing reorders under the reader.
 */
export function splitBack(back: Target[], seen: Set<string>): { shown: Target[]; fresh: Target[] } {
	const shown: Target[] = [];
	const fresh: Target[] = [];
	for (const t of [...back].sort(newestBackFirst)) {
		const key = backKey(t);
		if (key && !seen.has(key)) fresh.push(t);
		else shown.push(t);
	}
	return { shown, fresh };
}

export function matches(t: Target, query: string): boolean {
	const q = query.trim().toLowerCase();
	if (!q) return true;
	return `${t.name} ${t.address} ${t.resolved_ip ?? ''} ${t.method}`.toLowerCase().includes(q);
}
