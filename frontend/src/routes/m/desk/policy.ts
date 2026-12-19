// What the editor may turn into an image or an open link. Everything else stays text.

const IMAGE = /^(?:\.\.\/)?images\/([0-9a-f]{64}\.(?:png|jpg|webp|gif))$/;

/** Local address of a validated Desk image reference, or null. */
export function imageSource(url: string): string | null {
	const match = IMAGE.exec(url);
	return match ? `/api/m/desk/images/${match[1]}` : null;
}

/** The link target if its scheme may be opened, or null. */
export function linkTarget(url: string): string | null {
	return /^(?:desk:|https?:\/\/|mailto:)\S+$/i.test(url) ? url : null;
}
