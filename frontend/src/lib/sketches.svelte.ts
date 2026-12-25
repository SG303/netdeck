// What other modules need to show sketches and to open them on top of their page. The
// shell renders the editor (+layout.svelte), so no module imports the sketch module.

export interface SketchCard {
	id: string;
	title: string;
	customer: string;
	revision: number;
	modified: string;
	preview: boolean;
	images: boolean;
}

// Previews that are missing, one after the other. The shell provides `draw`.
let draw: ((id: string) => Promise<void>) | null = null;
let queue = Promise.resolve();
// Bookkeeping, not UI state.
// eslint-disable-next-line svelte/prefer-svelte-reactivity
const asked = new Set<string>();

export function drawPreviewsWith(renderer: (id: string) => Promise<void>): void {
	draw = renderer;
}

/** Asks for the picture of a sketch that has none, for example after a change by an agent.
 *  The server then reports `sketch.changed`, and whoever shows the sketch loads it again. */
export function needPreview(card: Pick<SketchCard, 'id' | 'modified' | 'preview'>): void {
	const key = `${card.id} ${card.modified}`;
	if (card.preview || !draw || asked.has(key)) return;
	asked.add(key);
	const renderer = draw;
	// Without a preview the sketch still opens; a reload tries again.
	queue = queue.then(() => renderer(card.id)).catch(() => {});
}

export const previewOf = (card: SketchCard) =>
	card.preview ? `/api/m/sketch/entries/${card.id}/preview/${encodeURIComponent(card.modified)}` : null;

export interface SketchRequest {
	/** Null: an empty sheet, stored with the first shape. */
	id: string | null;
	/** Customer of a new sketch. */
	customer: string;
	/** Label of the way back. */
	back: string;
	oncreated?: (sketch: { id: string; title: string }) => void;
	onclosed?: () => void;
}

class Sketchpad {
	request = $state.raw<SketchRequest | null>(null);

	open(request: SketchRequest) {
		this.request = request;
	}

	/** With a request: only if that one is still open. */
	close(request = this.request) {
		if (!request || this.request !== request) return;
		this.request = null;
		request.onclosed?.();
	}
}

export const sketchpad = new Sketchpad();
