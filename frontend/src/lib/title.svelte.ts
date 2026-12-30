// Page title shared between pages and the shell (which adds the missing count).
let page = $state.raw<() => string>(() => 'netdeck');

export const title = () => page();

/** A function, so that the title follows the language. */
export function setTitle(text: () => string): void {
	page = text;
}
