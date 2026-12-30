/** Whether what is on the screen has reached the server. */
import { tr } from '#lib/i18n/index.svelte.ts';
export type SaveState = 'saved' | 'saving' | 'unsaved';

export const saveLabel = (state: SaveState) =>
	({ saved: tr.common.saved, saving: tr.app.saving, unsaved: tr.common.notSaved })[state];
