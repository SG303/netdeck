import { tr } from '#lib/i18n/index.svelte.ts';
import { defaultKeymap, history, historyKeymap, indentWithTab } from '@codemirror/commands';
import { markdown } from '@codemirror/lang-markdown';
import { Annotation, Compartment, EditorState, Prec, StateEffect, StateField, Transaction, type Extension } from '@codemirror/state';
import { Decoration, drawSelection, dropCursor, EditorView, keymap, type DecorationSet } from '@codemirror/view';
import { GFM } from '@lezer/markdown';
import { changedLines, checkboxEdit, hasCheckbox, isReference, localTime, stampTime } from './format';
import { imageUpload } from './images';
import { noteLinks } from './links';
import { livePreview } from './preview';
import { theme } from './theme';

export interface EditorOptions {
	parent: HTMLElement;
	body: string;
	/** The loaded Vim extension, or an empty one. */
	vimMode: Extension;
	daily?: boolean;
	onchange: () => void;
	onerror: (text: string) => void;
	onlink: (target: string) => void;
}

/** Marks a document swap from outside (a reload), which is not a user edit. */
const external = Annotation.define<boolean>();

/** Briefly highlights the line a task opened (decision 26b). */
const flash = StateEffect.define<number | null>();
const flashed = StateField.define<DecorationSet>({
	create: () => Decoration.none,
	update(set, tr) {
		set = set.map(tr.changes);
		for (const effect of tr.effects) {
			if (effect.is(flash)) {
				set =
					effect.value === null
						? Decoration.none
						: Decoration.set([Decoration.line({ class: 'cm-flash' }).range(effect.value)]);
			}
		}
		return set;
	},
	provide: (field) => EditorView.decorations.from(field)
});

// Match the labelled Z key on both Swiss QWERTZ and QWERTY keyboards, before Vim.
const timeShortcut = (onerror: (text: string) => void) => Prec.highest(EditorView.domEventHandlers({
	keydown(event, view) {
		if (!event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.key.toLowerCase() !== 'z') {
			return false;
		}
		if (event.repeat) return true;
		const { doc, selection } = view.state;
		const line = doc.lineAt(selection.main.head);
		const stamp = stampTime(line.text, localTime(new Date()));
		if (!stamp) {
			onerror(tr.desk.thisLineRefersToA);
			return true;
		}
		const { from, to, insert } = stamp;
		const text = line.from + from + insert.trimEnd().length + 1;
		view.dispatch({
			changes: { from: line.from + from, to: line.from + to, insert },
			selection: { anchor: Math.max(text, selection.main.head + insert.length - (to - from)) },
			scrollIntoView: true,
			userEvent: 'input'
		});
		return true;
	}
}));

/** Alt+A makes the selected lines tasks; if all of them are, it removes their checkboxes.
 *  References to task notes stay as they are. */
const taskShortcut = (onerror: (text: string) => void) => Prec.highest(EditorView.domEventHandlers({
	keydown(event, view) {
		if (!event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.key.toLowerCase() !== 'a') {
			return false;
		}
		if (event.repeat) return true;
		const { doc, selection } = view.state;
		const { from, to, anchor, head, empty } = selection.main;
		const first = doc.lineAt(from).number;
		let last = doc.lineAt(to).number;
		// A selection that ends at the start of a line does not include that line.
		if (last > first && doc.line(last).from === to) last--;
		let lines = Array.from({ length: last - first + 1 }, (_, index) => doc.line(first + index));
		if (lines.length > 1) lines = lines.filter((line) => line.text.trim());
		const own = lines.filter((line) => !isReference(line.text));
		if (!own.length) {
			if (lines.length) onerror(tr.desk.referencesToTaskNotesStay);
			return true;
		}
		const add = own.some((line) => !hasCheckbox(line.text));
		const edits = own
			.filter((line) => !add || !hasCheckbox(line.text))
			.map((line) => {
				const edit = checkboxEdit(line.text, add);
				return { from: line.from + edit.from, to: line.from + edit.to, insert: edit.insert };
			});
		const changes = view.state.changes(edits);
		view.dispatch({
			changes,
			selection: empty
				? { anchor: Math.max(edits[0].from + edits[0].insert.length, changes.mapPos(head, 1)) }
				: { anchor: changes.mapPos(anchor, anchor < head ? -1 : 1), head: changes.mapPos(head, anchor < head ? 1 : -1) },
			scrollIntoView: true,
			userEvent: 'input'
		});
		return true;
	}
}));

export function createEditor(options: EditorOptions) {
	const mode = new Compartment();
	let wanted: boolean;
	const setVim = async (on: boolean) => {
		wanted = on;
		const extension = on ? (await import('./vim')).vimMode() : [];
		// Loading takes a moment; a later switch wins.
		if (wanted === on) view.dispatch({ effects: mode.reconfigure(extension) });
	};

	// A note opens for reading, with the cursor at the start. Before the first click that is
	// no place somebody chose.
	let placed = false;
	const view = new EditorView({
		parent: options.parent,
		state: EditorState.create({
			doc: options.body,
			extensions: [
				timeShortcut(options.onerror),
				taskShortcut(options.onerror),
				mode.of(options.vimMode),
				history(),
				drawSelection(),
				dropCursor(),
				EditorView.lineWrapping,
				EditorView.contentAttributes.of({ 'aria-label': options.daily ? tr.common.dailyNote : tr.desk.note }),
				markdown({
					// Headings are ATX only, as in the task grammar (issue #25, decision 7).
					extensions: [GFM, { remove: ['SetextHeading'] }],
					completeHTMLTags: false,
					pasteURLAsLink: false
				}),
				keymap.of([...defaultKeymap, ...historyKeymap, indentWithTab]),
				livePreview(options.onlink, options.daily),
				imageUpload(options.onerror),
				noteLinks(),
				flashed,
				theme,
				EditorView.updateListener.of((update) => {
					if (update.focusChanged && update.view.hasFocus) placed = true;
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
		setVim,
		/** Inserts a block on lines of its own: at the cursor, or at the end of an untouched note. */
		insertBlock(text: string) {
			const { doc, selection } = view.state;
			const line = doc.lineAt(placed ? selection.main.head : doc.length);
			const blank = !line.text.trim();
			// An empty line above and below keeps it out of the paragraphs around it.
			const above = blank ? (line.number > 1 && doc.line(line.number - 1).text.trim() ? '\n' : '') : '\n\n';
			const below = line.number < doc.lines && !doc.line(line.number + 1).text.trim() ? '' : '\n';
			const from = blank ? line.from : line.to;
			const insert = above + text + below;
			view.dispatch({
				changes: { from, to: line.to, insert },
				selection: { anchor: from + insert.length + (below ? 0 : 1) },
				scrollIntoView: true,
				userEvent: 'input'
			});
			placed = true;
		},
		/** Repeats a change of the stored text here and keeps what was typed since; false if
		 *  the lines it touches are no longer the same. */
		repeat(before: string, after: string) {
			const { doc } = view.state;
			const { at, removed, added } = changedLines(before, after);
			if (!removed.length && !added.length) return true;
			const known = before.split('\n');
			// An insertion has no lines of its own to compare, so the one above must match.
			const from = removed.length ? at : Math.max(0, at - 1);
			for (let index = from; index < at + removed.length; index++) {
				if (index >= doc.lines || doc.line(index + 1).text !== known[index]) return false;
			}
			const last = at + removed.length;
			let change;
			if (removed.length && added.length) {
				change = { from: doc.line(at + 1).from, to: doc.line(last).to, insert: added.join('\n') };
			} else if (added.length) {
				change =
					at < doc.lines
						? { from: doc.line(at + 1).from, insert: added.join('\n') + '\n' }
						: { from: doc.length, insert: '\n' + added.join('\n') };
			} else if (last < doc.lines) {
				change = { from: doc.line(at + 1).from, to: doc.line(last + 1).from };
			} else {
				change = { from: at ? doc.line(at).to : 0, to: doc.length };
			}
			view.dispatch({ changes: change });
			return true;
		},
		/** Replaces the whole text without counting as an edit or an undo step. */
		replace(body: string) {
			const head = Math.min(view.state.selection.main.head, body.length);
			view.dispatch({
				changes: { from: 0, to: view.state.doc.length, insert: body },
				selection: { anchor: head },
				annotations: [external.of(true), Transaction.addToHistory.of(false)]
			});
		},
		/** Cursor to the end of a 0-based line, scrolled into view and highlighted. */
		reveal(index: number) {
			const line = view.state.doc.line(Math.min(Math.max(index, 0) + 1, view.state.doc.lines));
			view.focus();
			view.dispatch({
				selection: { anchor: line.to },
				effects: [EditorView.scrollIntoView(line.from, { y: 'center' }), flash.of(line.from)]
			});
			setTimeout(() => view.dispatch({ effects: flash.of(null) }), 1600);
		},
		destroy: () => view.destroy()
	};
}

export type Editor = ReturnType<typeof createEditor>;
