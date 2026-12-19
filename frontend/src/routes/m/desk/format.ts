// Dates as the Desk mockups show them.

const pad = (n: number) => String(n).padStart(2, '0');

/** "Heute, 13:56", "15.12., 15:38" or "15.12.2025" for earlier years. */
export function changedAt(iso: string, now: Date = new Date()): string {
	const d = new Date(iso);
	const time = `${pad(d.getHours())}:${pad(d.getMinutes())}`;
	if (d.toDateString() === now.toDateString()) return `Heute, ${time}`;
	const day = `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.`;
	return d.getFullYear() === now.getFullYear() ? `${day}, ${time}` : `${day}${d.getFullYear()}`;
}
