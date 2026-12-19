import { defaultKeymap, history, historyKeymap, indentWithTab } from '@codemirror/commands';
import { markdown } from '@codemirror/lang-markdown';
import { Annotation, Compartment, EditorState, Transaction } from '@codemirror/state';
import { drawSelection, dropCursor, EditorView, keymap } from '@codemirror/view';
import { GFM } from '@lezer/markdown';
import { Vim, vim } from '@replit/codemirror-vim';
import { imageUpload } from './images';
import { noteLinks } from './links';
import { livePreview } from './preview';
import { theme } from './theme';

export interface EditorOptions {
	parent: HTMLElement;
	body: string;
	vim: boolean;
	onchange: () => void;
	onerror: (text: string) => void;
	onlink: (target: string) => void;
}

// Ctrl+V pastes in every Vim mode (also images); Ctrl+Q still selects a block.
// The default entry has no context, which only an explicit undefined matches.
Vim.unmap('<C-v>', undefined as unknown as string);
// jj leaves insert mode, a common and more ergonomic alternative to Escape.
Vim.map('jj', '<Esc>', 'insert');

/** Marks a document swap from outside (a reload), which is not a user edit. */
const external = Annotation.define<boolean>();

export function createEditor(options: EditorOptions) {
	const mode = new Compartment();
	const vimMode = (on: boolean) => (on ? vim({ status: true }) : []);

	const view = new EditorView({
		parent: options.parent,
		state: EditorState.create({
			doc: options.body,
			extensions: [
				mode.of(vimMode(options.vim)), // before every other key map
				history(),
				drawSelection(),
				dropCursor(),
				EditorView.lineWrapping,
				EditorView.contentAttributes.of({ 'aria-label': 'Notiz' }),
				markdown({
					// Headings are ATX only, as in the task grammar (issue #25, decision 7).
					extensions: [GFM, { remove: ['SetextHeading'] }],
					completeHTMLTags: false,
					pasteURLAsLink: false
				}),
				keymap.of([...defaultKeymap, ...historyKeymap, indentWithTab]),
				livePreview(options.onlink),
				imageUpload(options.onerror),
				noteLinks(),
				theme,
				EditorView.updateListener.of((update) => {
					if (update.docChanged && !update.transactions.some((tr) => tr.annotation(external))) {
						options.onchange();
					}
				})
			]
		})
	});

	return {
		text: () => view.state.doc.toString(),
		focus: () => view.focus(),
		setVim: (on: boolean) => view.dispatch({ effects: mode.reconfigure(vimMode(on)) }),
		/** Replaces the whole text without counting as an edit or an undo step. */
		replace(body: string) {
			const head = Math.min(view.state.selection.main.head, body.length);
			view.dispatch({
				changes: { from: 0, to: view.state.doc.length, insert: body },
				selection: { anchor: head },
				annotations: [external.of(true), Transaction.addToHistory.of(false)]
			});
		},
		destroy: () => view.destroy()
	};
}

export type Editor = ReturnType<typeof createEditor>;
