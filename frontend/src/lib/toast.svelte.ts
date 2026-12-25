// Toasts only confirm finished actions; anything that needs attention stays in place.
export type ToastLink = { label: string } & ({ href: string } | { action: () => void });
export const toasts = $state<{ id: number; text: string; link?: ToastLink }[]>([]);
let next = 1;

/** An optional link leads to what was just created, or takes the change back ("Erledigt · Rückgängig"). */
export function toast(text: string, link?: ToastLink): void {
	const id = next++;
	toasts.push({ id, text, link });
	setTimeout(() => dismiss(id), link ? 6000 : 3200);
}

export function dismiss(id: number): void {
	const index = toasts.findIndex((t) => t.id === id);
	if (index >= 0) toasts.splice(index, 1);
}
