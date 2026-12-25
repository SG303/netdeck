// Draws missing previews. Only a browser can do that, so a sketch an agent has changed has
// none until one is needed.
import { api } from '#lib/api.ts';
import { loadEditor } from './load';
import type { Entry } from './model';

export async function drawPreview(id: string): Promise<void> {
	const [entry, { renderScene }] = await Promise.all([
		api.get<Entry>(`/api/m/sketch/entries/${id}`),
		loadEditor()
	]);
	if (entry.preview) return;
	const preview = await renderScene(entry.scene);
	// Refused if the sketch has changed meanwhile; that change asks for its own preview.
	if (preview) await api.put(`/api/m/sketch/entries/${id}/preview`, { revision: entry.revision, preview });
}
