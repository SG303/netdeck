// Shapes of the sketch API and small helpers shared by its pages.

export interface ListItem {
	id: string;
	title: string;
	customer: string;
	revision: number;
	modified: string;
	preview: boolean;
	images: boolean;
}

export interface Version {
	id: number;
	reason: 'edit' | 'restore' | 'agent';
	saved: string;
	preview: boolean;
	images: boolean;
}

/** Answer to a save; `files` maps Excalidraw file IDs to image names in netdeck. */
export interface Saved {
	id: string;
	title: string;
	customer: string;
	revision: number;
	created: string;
	modified: string;
	files: Record<string, string>;
}

export interface Scene {
	elements: unknown[];
	appState: Record<string, unknown>;
	files: Record<string, { name: string; type: string }>;
}

export interface Entry extends Saved {
	scene: Scene;
}

/** The drawing as the API stores it. Images netdeck already has are only named. */
export interface Drawing {
	elements: unknown[];
	app_state: Record<string, unknown>;
	files: Record<string, string>;
	images: Record<string, string>;
	preview: string | null;
}

// getRandomValues also works over plain HTTP (the LAN test instance), randomUUID does not.
const random = (length: number) => crypto.getRandomValues(new Uint8Array(length));
const hex = (bytes: Uint8Array) => Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');

/** Identifies this tab in live events, so it can skip its own changes. */
export const CLIENT = hex(random(12));

export const newSession = () => hex(random(12));

export function newId(): string {
	const bytes = random(16);
	bytes[6] = (bytes[6] & 0x0f) | 0x40;
	bytes[8] = (bytes[8] & 0x3f) | 0x80;
	return hex(bytes).replace(/^(.{8})(.{4})(.{4})(.{4})(.{12})$/, '$1-$2-$3-$4-$5');
}

const pad = (n: number) => String(n).padStart(2, '0');

/** "Skizze 25.12.2026, 16:55" */
export function defaultTitle(now = new Date()): string {
	const day = `${pad(now.getDate())}.${pad(now.getMonth() + 1)}.${now.getFullYear()}`;
	return `Skizze ${day}, ${pad(now.getHours())}:${pad(now.getMinutes())}`;
}

/** A file name that Windows accepts as well. */
export function fileName(title: string): string {
	const name = Array.from(title, (c) => (c < ' ' || '<>:"/\\|?*'.includes(c) ? '-' : c)).join('');
	return name.trim().replace(/[. ]+$/, '') || 'Skizze';
}

const preview = (base: string, stamp: string) => `/api/m/sketch/${base}/preview/${encodeURIComponent(stamp)}`;

export const previewOf = (item: ListItem) =>
	item.preview ? preview(`entries/${item.id}`, item.modified) : null;
export const versionPreview = (version: Version) =>
	version.preview ? preview(`versions/${version.id}`, version.saved) : null;
