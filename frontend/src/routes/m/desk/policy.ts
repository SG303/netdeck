// What the editor may turn into an image or an open link. Everything else stays text.

const SKETCH = /^sketch:([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})$/;
const IMAGE = /^(?:\.\.\/)?images\/([0-9a-f]{64}\.(?:png|jpg|webp|gif))$/;

/** Local address of a validated Desk image reference, or null. */
export function imageSource(url: string): string | null {
	const match = IMAGE.exec(url);
	return match ? `/api/m/desk/images/${match[1]}` : null;
}

/** The ID of a sketch in netdeck (`sketch:<uuid>`), or null. */
export function sketchId(url: string): string | null {
	return SKETCH.exec(url)?.[1] ?? null;
}

/** The link target if its scheme may be opened, or null. */
export function linkTarget(url: string): string | null {
	return sketchId(url) || /^(?:desk:|https?:\/\/|mailto:)\S+$/i.test(url) ? url : null;
}
