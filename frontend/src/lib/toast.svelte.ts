// Toasts only confirm finished actions; anything that needs attention stays in place.
export const toasts = $state<{ id: number; text: string }[]>([]);
let next = 1;

export function toast(text: string): void {
	const id = next++;
	toasts.push({ id, text });
	setTimeout(() => {
		const index = toasts.findIndex((t) => t.id === id);
		if (index >= 0) toasts.splice(index, 1);
	}, 3200);
}
