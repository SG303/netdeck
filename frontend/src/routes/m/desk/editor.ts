import { defaultKeymap, history, historyKeymap, indentWithTab } from '@codemirror/commands';
import { markdown } from '@codemirror/lang-markdown';
import { Compartment, EditorState } from '@codemirror/state';
import { drawSelection, dropCursor, EditorView, keymap } from '@codemirror/view';
import { GFM } from '@lezer/markdown';
import { Vim, vim } from '@replit/codemirror-vim';
import { imageUpload } from './images';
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
				theme,
				EditorView.updateListener.of((update) => {
					if (update.docChanged) options.onchange();
				})
			]
		})
	});

	return {
		text: () => view.state.doc.toString(),
		focus: () => view.focus(),
		setVim: (on: boolean) => view.dispatch({ effects: mode.reconfigure(vimMode(on)) }),
		destroy: () => view.destroy()
	};
}

export type Editor = ReturnType<typeof createEditor>;
