import { tr } from '#lib/i18n/index.svelte.ts';
import { goto } from '$app/navigation';

/** The lists a note opens from (`?from=`), for the way back with their search and filters. */
const LISTS = { get tasks() { return tr.desk.tasks; }, get notes() { return tr.common.notes; } };
export type List = keyof typeof LISTS;

export function openedFrom(url: { searchParams: { get(name: string): string | null } }): List | null {
	const from = url.searchParams.get('from');
	return from === 'tasks' || from === 'notes' ? from : null;
}

export const backLabel = (list: List) => tr.desk.backTo(LISTS[list]);

export function goBack(list: List): void {
	// A note opened in a new tab has no list behind it.
	if (history.length > 1) history.back();
	else void goto(`/m/desk/${list}`);
}
