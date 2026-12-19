// [[ opens a list of notes; the choice becomes a regular Markdown link (decision 14b).
import {
	acceptCompletion,
	autocompletion,
	type CompletionContext,
	type CompletionResult
} from '@codemirror/autocomplete';
import { Prec, type Extension } from '@codemirror/state';
import { keymap } from '@codemirror/view';
import { api } from '#lib/api.ts';
import { KIND, linkMarkdown, type LinkChoice } from './model';

async function suggest(context: CompletionContext): Promise<CompletionResult | null> {
	const typed = context.matchBefore(/\[\[[^[\]\n]*$/);
	if (!typed) return null;
	let choices: LinkChoice[];
	try {
		choices = await api.get<LinkChoice[]>(
			`/api/m/desk/links?q=${encodeURIComponent(typed.text.slice(2))}`
		);
	} catch {
		return null;
	}
	if (context.aborted) return null;
	return {
		from: typed.from,
		filter: false,
		options: choices.map((choice) => ({
			label: choice.title,
			detail: [choice.customer, KIND[choice.kind]].filter(Boolean).join('  '),
			apply: linkMarkdown(choice)
		}))
	};
}

export function noteLinks(): Extension {
	return [
		autocompletion({ override: [suggest], icons: false, defaultKeymap: true }),
		// Tab accepts as well; Enter and Escape come with the list's own key map. In Vim
		// mode Escape also leaves insert mode, as it does with Vim's own completion menu.
		Prec.highest(keymap.of([{ key: 'Tab', run: acceptCompletion }]))
	];
}
