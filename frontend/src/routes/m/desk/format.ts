// Dates as the Desk mockups show them.

const pad = (n: number) => String(n).padStart(2, '0');

export const leadingTime = /^(?:[01]\d|2[0-3]):[0-5]\d(?=\s|$)/;

export function localTime(d: Date): string {
	return `${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** "Heute, 13:56", "15.12., 15:38" or "15.12.2025" for earlier years. */
export function changedAt(iso: string, now: Date = new Date()): string {
	const d = new Date(iso);
	const time = localTime(d);
	if (d.toDateString() === now.toDateString()) return `Heute, ${time}`;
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

/** A follow-up is due when it is today or earlier (decision 12). */
export function isDue(followUp: string | null, now: Date = new Date()): boolean {
	return Boolean(followUp) && followUp! <= isoDay(now);
}

/** "Heute", "Gestern", "Morgen" or "22.12." for follow-up dates. */
export function followUpLabel(followUp: string, now: Date = new Date()): string {
	const [y, m, d] = followUp.split('-').map(Number);
	const days = Math.round(
		(new Date(y, m - 1, d).getTime() - new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()) /
			86_400_000
	);
	if (days === 0) return 'Heute';
	if (days === -1) return 'Gestern';
	if (days === 1) return 'Morgen';
	return `${pad(d)}.${pad(m)}.${y === now.getFullYear() ? '' : y}`;
}

/** Plain text for the copy button: title, "Kunde · Ticket", blank line, Markdown (decision 26). */
export function copyText(title: string, customer: string, ticket: string, markdown = ''): string {
	const lines = [title];
	const meta = [customer, ticket].filter(Boolean).join(' · ');
	if (meta) lines.push(meta);
	if (markdown.trim()) lines.push('', markdown.trimEnd());
	return lines.join('\n');
}
