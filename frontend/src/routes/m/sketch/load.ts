/** Loads Excalidraw and React, only where a sketch is edited or imported. */
export function loadEditor() {
	// Without this path Excalidraw does not find its fonts.
	(window as Window & { EXCALIDRAW_ASSET_PATH?: string }).EXCALIDRAW_ASSET_PATH = '/excalidraw/';
	return import('./editor');
}
