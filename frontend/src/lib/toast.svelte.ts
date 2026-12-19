// Toasts only confirm finished actions; anything that needs attention stays in place.
export const toasts = $state<{ id: number; text: string; link?: { label: string; href: string } }[]>([]);
let next = 1;

/** An optional link leads to what was just created ("Task erstellt · Öffnen"). */
export function toast(text: string, link?: { label: string; href: string }): void {
	const id = next++;
	toasts.push({ id, text, link });
	setTimeout(() => {
		const index = toasts.findIndex((t) => t.id === id);
		if (index >= 0) toasts.splice(index, 1);
	}, link ? 6000 : 3200);
}
