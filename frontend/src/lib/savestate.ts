/** Whether what is on the screen has reached the server. */
export type SaveState = 'saved' | 'saving' | 'unsaved';

export const saveLabel = (state: SaveState) =>
	({ saved: 'Gespeichert', saving: 'Speichert …', unsaved: 'Nicht gespeichert' })[state];
