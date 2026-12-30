// The question before something that cannot be undone. One dialog in the shell
// (components/Ask.svelte) shows it, so that pages only wait for the answer.
import { tr } from '#lib/i18n/index.svelte.ts';
export interface Question {
	title: string;
	text?: string;
	/** Label of the button that goes on, with the same word as the button that asked. */
	action: string;
	/** Deletes or discards something. */
	danger?: boolean;
}

export const asked = $state<{ question: Question | null }>({ question: null });
let answer: ((yes: boolean) => void) | undefined;

export function ask(question: Question): Promise<boolean> {
	reply(false);
	asked.question = question;
	return new Promise((resolve) => (answer = resolve));
}

export function reply(yes: boolean): void {
	const resolve = answer;
	answer = undefined;
	asked.question = null;
	resolve?.(yes);
}

export const askDiscard = () =>
	ask({
		title: tr.app.discardChanges,
		text: tr.app.anythingNotSavedYetWill,
		action: tr.common.discard,
		danger: true
	});
