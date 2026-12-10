// Page title shared between pages and the shell (which adds the missing count).
export const title = $state({ page: 'netdeck' });

export function setTitle(text: string): void {
	title.page = text;
}
