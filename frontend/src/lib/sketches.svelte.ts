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
