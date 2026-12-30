// Dates as the Desk mockups show them.
import { tr } from '#lib/i18n/index.svelte.ts';

const pad = (n: number) => String(n).padStart(2, '0');

export const leadingTime = /^(?:[01]\d|2[0-3]):[0-5]\d(?=\s|$)/;

/** The list marker and checkbox in front of an item's text. */
const itemStart = /^[ \t]*(?:[-*+]|\d{1,9}[.)])[ \t]+(?:\[[ xX]\](?:[ \t]+|$))?/;
const reference = /^[ \t]*(?:[-*+]|\d{1,9}[.)])[ \t]+\[(?:\\.|[^\]\\])*\]\(desk:[0-9a-f-]{36}\)[ \t]*$/;

/** The change that puts a time in front of a line's text or updates the one there. It goes
 *  after a list marker and checkbox: before them, the line would no longer be a task.
 *  Null for a reference to a task note, which has to stay alone on its line. */
export function stampTime(line: string, time: string): { from: number; to: number; insert: string } | null {
	if (reference.test(line)) return null;
	const from = itemStart.exec(line)?.[0].length ?? 0;
	const rest = line.slice(from);
	const old = leadingTime.exec(rest)?.[0] ?? '';
	const gap = /\]$/.test(line.slice(0, from)) ? ' ' : '';
	return { from, to: from + old.length, insert: gap + time + (old && rest.length > old.length ? '' : ' ') };
}

// Indentation, list marker and checkbox at the start of a line, all optional.
const linePrefix = /^([ \t]*)(?:([-*+]|\d{1,9}[.)])(?:[ \t]+|$)(\[[ xX]\](?:[ \t]+|$))?)?/;

export const isReference = (line: string) => reference.test(line);
export const hasCheckbox = (line: string) => Boolean(linePrefix.exec(line)![3]);

/** The change within a line that adds an open checkbox (and a list marker if it has none) or
 *  removes the checkbox and keeps the list item. */
export function checkboxEdit(line: string, add: boolean): { from: number; to: number; insert: string } {
	const [prefix, indent, marker = ''] = linePrefix.exec(line)!;
	const insert = add ? (marker ? ' [ ] ' : '- [ ] ') : ' ';
	return { from: indent.length + marker.length, to: prefix.length, insert };
}

export function localTime(d: Date): string {
	return `${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** "Heute, 13:56", "15.12., 15:38" or "15.12.2025" for earlier years. */
export function changedAt(iso: string, now: Date = new Date()): string {
	const d = new Date(iso);
	const time = localTime(d);
	if (d.toDateString() === now.toDateString()) return tr.desk.today2(time);
	const day = `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.`;
	return d.getFullYear() === now.getFullYear() ? `${day}, ${time}` : `${day}${d.getFullYear()}`;
}

/** Local calendar date as YYYY-MM-DD. */
export function isoDay(d: Date): string {
	return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

/** The suggested follow-up: n working days later, Monday to Friday, no holidays (decision 6). */
export function addWorkingDays(from: Date, n: number): string {
	const d = new Date(from.getFullYear(), from.getMonth(), from.getDate());
	let left = n;
	while (left > 0) {
		d.setDate(d.getDate() + 1);
		if (d.getDay() !== 0 && d.getDay() !== 6) left--;
	}
	return isoDay(d);
}

function parseDay(day: string): Date {
	const [y, m, d] = day.split('-').map(Number);
	return new Date(y, m - 1, d);
}

/** "Mo 21.12." or "Mo 04.01.2027" for another year. */
export function dayLabel(day: string, now: Date = new Date()): string {
	const d = parseDay(day);
	const year = d.getFullYear() === now.getFullYear() ? '' : d.getFullYear();
	return `${tr.common.weekdays[d.getDay()]} ${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${year}`;
}

/** The date of a task: "Heute", "Seit gestern", "Seit Di 15.12.", "Morgen" or "Mo 21.12.". */
export function dueLabel(day: string, now: Date = new Date()): string {
	const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
	const days = Math.round((parseDay(day).getTime() - today.getTime()) / 86_400_000);
	if (days === 0) return tr.desk.today;
	if (days === 1) return tr.desk.tomorrow;
	if (days === -1) return tr.desk.sinceYesterday;
	return days < 0 ? tr.desk.since(dayLabel(day, now)) : dayLabel(day, now);
}

/** Suggestions for the task menu by date; the first label wins when two fall on one day. */
export function quickDates(now: Date = new Date()): { label: string; day: string }[] {
	const plus = (n: number) => isoDay(new Date(now.getFullYear(), now.getMonth(), now.getDate() + n));
	const all = [
		{ label: tr.desk.tomorrow, day: plus(1) },
		{ label: tr.desk.nextMonday, day: plus((8 - now.getDay()) % 7 || 7) },
		{ label: tr.desk.in3WorkingDays, day: addWorkingDays(now, 3) },
		{ label: tr.desk.in2Weeks, day: plus(14) }
	];
	return all
		.filter((choice, index) => all.findIndex((other) => other.day === choice.day) === index)
		.sort((a, b) => a.day.localeCompare(b.day));
}

/** Open tasks of a project that its own plan does not count. */
export const relatedLabel = (n: number) => tr.desk.openIn(n, n === 1 ? tr.desk.aRelatedNote : tr.desk.relatedNotes);

/** The one run of lines that differs between two texts, at a 0-based line of the first. */
export function changedLines(before: string, after: string): { at: number; removed: string[]; added: string[] } {
	const a = before.split('\n');
	const b = after.split('\n');
	const shorter = Math.min(a.length, b.length);
	let at = 0;
	while (at < shorter && a[at] === b[at]) at++;
	let tail = 0;
	while (tail < shorter - at && a[a.length - 1 - tail] === b[b.length - 1 - tail]) tail++;
	return { at, removed: a.slice(at, a.length - tail), added: b.slice(at, b.length - tail) };
}

/** Plain text for the copy button: title, "Kunde · Ticket", blank line, Markdown (decision 26). */
export function copyText(title: string, customer: string, ticket: string, markdown = ''): string {
	const lines = [title];
	const meta = [customer, ticket].filter(Boolean).join(' · ');
	if (meta) lines.push(meta);
	if (markdown.trim()) lines.push('', markdown.trimEnd());
	return lines.join('\n');
}
