// Time and number formatting for the UI (Swiss conventions in both languages).
// Times are shown as local clock times, as in the Excel protocol.

import { tr } from '#lib/i18n/index.svelte.ts';

const pad = (n: number) => String(n).padStart(2, '0');

function sameDay(a: Date, b: Date): boolean {
	return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
}

/** "22:07" today, "03.12. 21:05" on other days. */
export function clock(iso: string | null | undefined, now: Date = new Date()): string {
	if (!iso) return '';
	const d = new Date(iso);
	const time = `${pad(d.getHours())}:${pad(d.getMinutes())}`;
	return sameDay(d, now) ? time : `${pad(d.getDate())}.${pad(d.getMonth() + 1)}. ${time}`;
}

/** "heute 08:12", "gestern 08:05" or "07.12.2026 21:40". */
export function dayTime(iso: string | null | undefined, now: Date = new Date()): string {
	if (!iso) return '';
	const d = new Date(iso);
	const time = `${pad(d.getHours())}:${pad(d.getMinutes())}`;
	if (sameDay(d, now)) return tr.common.todayAt(time);
	const yesterday = new Date(now);
	yesterday.setDate(now.getDate() - 1);
	if (sameDay(d, yesterday)) return tr.common.yesterdayAt(time);
	return `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()} ${time}`;
}

/** "27.11.2026" */
export function date(iso: string | null | undefined): string {
	if (!iso) return '';
	const d = new Date(iso);
	return `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()}`;
}

/** "45 s", "71 min", "1 h 58 min". */
export function duration(seconds: number): string {
	const s = Math.max(0, Math.round(seconds));
	if (s < 60) return `${s} s`;
	const minutes = Math.floor(s / 60);
	// Up to 99 minutes read better as minutes ("71 min"), longer as "1 h 58 min".
	if (minutes < 100) return tr.app.min(minutes);
	const h = Math.floor(minutes / 60);
	const m = minutes % 60;
	return m ? tr.app.hMin(h, m) : `${h} h`;
}

export function secondsBetween(from: string, to: string | Date = new Date()): number {
	const end = typeof to === 'string' ? new Date(to).getTime() : to.getTime();
	return (end - new Date(from).getTime()) / 1000;
}

/** "vor 1 min", "vor 3 h", "jetzt". */
export function ago(iso: string | null | undefined, now: Date = new Date()): string {
	if (!iso) return '';
	const s = secondsBetween(iso, now);
	if (s < 45) return tr.common.justNow;
	if (s < 3600) return tr.common.minutesAgo(Math.max(1, Math.round(s / 60)));
	if (s < 86400) return tr.common.hoursAgo(Math.round(s / 3600));
	return clock(iso, now);
}

/** "4,1 MB" */
export function size(bytes: number): string {
	if (bytes < 1024) return `${bytes} B`;
	if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
	return `${(bytes / 1024 / 1024).toFixed(1).replace('.', tr.common.decimal)} MB`;
}

export function plural(n: number, one: string, many: string): string {
	return `${n} ${n === 1 ? one : many}`;
}
