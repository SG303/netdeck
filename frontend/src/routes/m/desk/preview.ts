// Live preview: decorations only, the document text is never touched. Markup is
// hidden except on lines that hold the cursor or a selection.
import { tr } from '#lib/i18n/index.svelte.ts';
import { syntaxTree } from '@codemirror/language';
import { StateEffect, type Extension, type Range } from '@codemirror/state';
import {
	Decoration,
	EditorView,
	ViewPlugin,
	WidgetType,
	type DecorationSet,
	type ViewUpdate
} from '@codemirror/view';
import type { SyntaxNode } from '@lezer/common';
import { mount, unmount } from 'svelte';
import { dayLabel, leadingTime } from './format';
import { imageSource, linkTarget, sketchId } from './policy';
import SketchEmbed from './SketchEmbed.svelte';

/** Width of one list level in pixels; the text of an item always starts at level * INDENT. */
const INDENT = 26;

class Prefix extends WidgetType {
	constructor(
		readonly label: string,
		readonly width: number
	) {
		super();
	}
	override eq(other: Prefix) {
		return other.label === this.label && other.width === this.width;
	}
	toDOM() {
		const span = document.createElement('span');
		span.className = this.label ? 'cm-hang cm-marker' : 'cm-hang';
		span.style.width = `${this.width}px`;
		span.textContent = this.label;
		return span;
	}
}

/** The date of a task line ("⏳ 2026-12-29") in readable form. */
class Stamp extends WidgetType {
	constructor(readonly label: string) {
		super();
	}
	override eq(other: Stamp) {
		return other.label === this.label;
	}
	toDOM() {
		const span = document.createElement('span');
		span.className = 'cm-stamp';
		span.textContent = `⏳ ${this.label}`;
		return span;
	}
}

// Display only: tasks.py decides what counts as a date.
const taskDate = /⏳\ufe0f? ?(\d{4}-\d\d-\d\d)(?= *(?:⭐\ufe0f?)? *$)/;

class Checkbox extends WidgetType {
	constructor(readonly checked: boolean) {
		super();
	}
	override eq(other: Checkbox) {
		return other.checked === this.checked;
	}
	toDOM(view: EditorView) {
		const box = document.createElement('input');
		box.type = 'checkbox';
		box.className = 'cm-check tick';
		box.checked = this.checked;
		box.tabIndex = -1;
		box.setAttribute('aria-label', tr.common.done);
		// Keep cursor and focus where they are; the click only edits one character.
		box.addEventListener('mousedown', (event) => event.preventDefault());
		box.addEventListener('click', (event) => {
			event.preventDefault();
			const from = view.posAtDOM(box);
			const marker = view.state.sliceDoc(from, from + 3);
			if (!/^\[[ xX]\]$/.test(marker)) return;
			view.dispatch({
				changes: { from: from + 1, to: from + 2, insert: marker === '[ ]' ? 'x' : ' ' },
				userEvent: 'input.toggle'
			});
		});
		return box;
	}
	override ignoreEvent() {
		return true;
	}
}

// Known sizes keep the layout stable when an image element is created again.
const sizes = new Map<string, { width: number; height: number }>();

class Picture extends WidgetType {
	constructor(
		readonly src: string,
		readonly alt: string
	) {
		super();
	}
	override eq(other: Picture) {
		return other.src === this.src && other.alt === this.alt;
	}
	toDOM(view: EditorView) {
		const img = document.createElement('img');
		const size = sizes.get(this.src);
		if (size) {
			img.width = size.width;
			img.height = size.height;
		}
		img.className = 'cm-picture';
		img.alt = this.alt || tr.desk.image;
		img.draggable = false;
		img.addEventListener('load', () => {
			sizes.set(this.src, { width: img.naturalWidth, height: img.naturalHeight });
			view.requestMeasure();
		});
		img.addEventListener('error', () => {
			const missing = document.createElement('span');
			missing.className = 'cm-missing';
			missing.textContent = tr.desk.imageNotFound;
			img.replaceWith(missing);
			view.requestMeasure();
		});
		img.src = this.src;
		return img;
	}
	override ignoreEvent() {
		return false;
	}
}

const embeds = new WeakMap<HTMLElement, ReturnType<typeof mount>>();

class Sketch extends WidgetType {
	constructor(
		readonly id: string,
		readonly label: string,
		readonly open: (target: string) => void
	) {
		super();
	}
	override eq(other: Sketch) {
		return other.id === this.id && other.label === this.label;
	}
	toDOM(view: EditorView) {
		const dom = document.createElement('span');
		dom.className = 'cm-sketch';
		const props = {
			id: this.id,
			label: this.label,
			onopen: () => this.open(`sketch:${this.id}`),
			onresize: () => view.requestMeasure()
		};
		embeds.set(dom, mount(SketchEmbed, { target: dom, props }));
		return dom;
	}
	override destroy(dom: HTMLElement) {
		const embed = embeds.get(dom);
		if (embed) void unmount(embed);
	}
	override ignoreEvent() {
		return true;
	}
}

const hidden = Decoration.replace({});
const hash = Decoration.mark({ class: 'cm-hash cm-dim' });
const dim = Decoration.mark({ class: 'cm-dim' });
const inline: Record<string, Decoration> = {
	StrongEmphasis: Decoration.mark({ class: 'cm-strong' }),
	Emphasis: Decoration.mark({ class: 'cm-em' }),
	Strikethrough: Decoration.mark({ class: 'cm-strike' }),
	InlineCode: Decoration.mark({ class: 'cm-inline-code' })
};
const done = Decoration.mark({ class: 'cm-done' });

/** Numbers of the lines whose markup is visible. */
function activeLines(view: EditorView): Set<number> {
	const lines = new Set<number>();
	if (!view.hasFocus) return lines;
	const { doc, selection } = view.state;
	for (const range of selection.ranges) {
		const last = doc.lineAt(range.to).number;
		for (let n = doc.lineAt(range.from).number; n <= last; n++) lines.add(n);
	}
	return lines;
}

function listLevel(node: SyntaxNode): number {
	let level = 0;
	for (let n = node.parent; n; n = n.parent) if (n.name === 'ListItem') level++;
	return level;
}

function decorate(
	view: EditorView,
	active: Set<number>,
	daily: boolean,
	open: (target: string) => void
): DecorationSet {
	const { doc } = view.state;
	const { from: start, to: end } = view.viewport;
	const out: Range<Decoration>[] = [];
	const isActive = (pos: number) => active.has(doc.lineAt(pos).number);
	const add = (deco: Decoration, from: number, to = from) => {
		if (to > from) out.push(deco.range(from, to));
	};
	const hide = (from: number, to: number) => {
		// Replacing a line break is not allowed here, so such markup stays visible.
		if (doc.lineAt(from).to < to) return;
		add(isActive(from) ? dim : hidden, from, to);
	};
	const eachLine = (node: SyntaxNode, className: (first: boolean, last: boolean) => string) => {
		const last = doc.lineAt(node.to).number;
		const first = doc.lineAt(node.from).number;
		const until = Math.min(last, doc.lineAt(end).number);
		for (let n = Math.max(first, doc.lineAt(start).number); n <= until; n++) {
			out.push(Decoration.line({ class: className(n === first, n === last) }).range(doc.line(n).from));
		}
	};
	/** Places a list prefix in front of the text column, whether it is rendered or raw. */
	const hang = (from: number, to: number, level: number, label: string, box: boolean) => {
		const width = level * INDENT;
		out.push(
			Decoration.line({ class: 'cm-li', attributes: { style: `--w:${width}px` } }).range(
				doc.lineAt(from).from
			)
		);
		if (isActive(from)) {
			// The checkbox stays a clickable widget on the cursor line too (as in Obsidian).
			const hangs = box ? width - INDENT : width;
			add(
				Decoration.mark({ class: 'cm-hang cm-dim', attributes: { style: `width:${hangs}px` } }),
				from,
				to
			);
		} else {
			const widget = new Prefix(label, box ? width - INDENT : width);
			add(Decoration.replace({ widget }), from, to);
		}
	};

	// Align leading times in the journal margin without changing the Markdown.
	if (daily) {
		for (let n = doc.lineAt(start).number; n <= doc.lineAt(end).number; n++) {
			const line = doc.line(n);
			if (leadingTime.test(line.text) && line.length > 5) {
				add(Decoration.mark({ class: 'cm-time' }), line.from, line.from + 6);
			}
		}
	}

	syntaxTree(view.state).iterate({
		from: start,
		to: end,
		enter: (ref) => {
			const { name, from, to } = ref;
			if (name in inline) {
				add(inline[name], from, to);
				return;
			}
			if (name.startsWith('ATXHeading')) {
				const level = name.slice(-1);
				const line = doc.lineAt(from);
				out.push(Decoration.line({ class: `cm-h cm-h${level}` }).range(line.from));
				return;
			}
			switch (name) {
				case 'HeaderMark': {
					const line = doc.lineAt(from);
					const opening = from === ref.node.parent?.from;
					if (!opening) {
						const gap = /[ \t]*$/.exec(doc.sliceString(line.from, from))![0].length;
						hide(from - gap, to);
						return;
					}
					const gap = /^[ \t]*/.exec(doc.sliceString(to, line.to))![0].length;
					if (to + gap === line.to && !isActive(from)) return; // empty heading
					if (isActive(from)) add(hash, from, to + gap);
					else hide(from, to + gap);
					return;
				}
				case 'EmphasisMark':
				case 'StrikethroughMark':
				case 'CodeMark':
					hide(from, to);
					return;
				case 'QuoteMark':
					{
						const until = doc.sliceString(to, to + 1) === ' ' ? to + 1 : to;
						if (isActive(from)) add(hash, from, until);
						else hide(from, until);
					}
					return;
				case 'Blockquote':
					eachLine(ref.node, () => 'cm-quote');
					return;
				case 'FencedCode':
				case 'CodeBlock':
					eachLine(
						ref.node,
						(first, last) => `cm-code${first ? ' cm-code-first' : ''}${last ? ' cm-code-last' : ''}`
					);
					return;
				case 'CodeInfo':
					add(Decoration.mark({ class: 'cm-info' }), from, to);
					return;
				case 'Table':
					eachLine(ref.node, () => 'cm-table');
					return false;
				case 'HTMLBlock':
				case 'HTMLTag':
				case 'CommentBlock':
				case 'Comment':
				case 'LinkReference':
					return false;
				case 'HorizontalRule':
					if (!isActive(from)) {
						out.push(Decoration.line({ class: 'cm-rule' }).range(doc.lineAt(from).from));
					}
					hide(from, to);
					return;
				case 'ListMark': {
					const line = doc.lineAt(from);
					const before = /[ \t]*$/.exec(doc.sliceString(line.from, from))![0].length;
					const after = /^[ \t]*/.exec(doc.sliceString(to, line.to))![0].length;
					const box = ref.node.nextSibling?.name === 'Task';
					const mark = doc.sliceString(from, to);
					const label = box ? '' : /^\d/.test(mark) ? mark : '•';
					hang(from - before, to + after, listLevel(ref.node), label, box);
					return;
				}
				case 'TaskMarker': {
					const checked = doc.sliceString(from, to) !== '[ ]';
					const gap = doc.sliceString(to, to + 1) === ' ' ? 1 : 0;
					add(Decoration.replace({ widget: new Checkbox(checked) }), from, to + gap);
					if (checked) add(done, to + gap, ref.node.parent!.to);
					const line = doc.lineAt(from);
					const date = taskDate.exec(line.text);
					if (date && !isActive(from)) {
						const at = line.from + date.index;
						add(Decoration.replace({ widget: new Stamp(dayLabel(date[1])) }), at, at + date[0].length);
					}
					return;
				}
				case 'Paragraph':
				case 'Task': {
					// Further lines of a list item line up with its text.
					const level = listLevel(ref.node);
					if (!level) return;
					const item = ref.node.parent!;
					const until = Math.min(to, end);
					for (let pos = Math.max(from, start); pos <= until; pos = doc.lineAt(pos).to + 1) {
						const line = doc.lineAt(pos);
						if (line.from <= item.from) continue;
						const gap = /^[ \t]*/.exec(line.text)![0].length;
						if (gap) hang(line.from, line.from + gap, level, '', false);
					}
					return;
				}
				case 'Image': {
					const url = ref.node.getChild('URL');
					const target = url ? doc.sliceString(url.from, url.to) : '';
					const src = imageSource(target);
					const sketch = sketchId(target);
					if ((src || sketch) && doc.lineAt(from).to >= to) {
						const marks = ref.node.getChildren('LinkMark');
						const label = doc.sliceString(marks[0].to, marks[1].from);
						const widget = sketch
							? new Sketch(sketch, label.replace(/\\([\\[\]])/g, '$1'), open)
							: new Picture(src!, label);
						if (isActive(from)) {
							add(dim, from, to);
							out.push(Decoration.widget({ widget, side: 1 }).range(to));
						} else add(Decoration.replace({ widget }), from, to);
					}
					return false;
				}
				case 'Link': {
					const marks = ref.node.getChildren('LinkMark');
					const url = ref.node.getChildren('URL').at(-1);
					if (marks.length < 4 || !url || url.from < marks[2].to) return;
					const target = linkTarget(doc.sliceString(url.from, url.to));
					if (!target || marks[0].to === marks[1].from || doc.lineAt(from).to < to) return;
					hide(from, marks[0].to);
					link(marks[0].to, marks[1].from, target);
					hide(marks[1].from, to);
					return;
				}
				case 'URL': {
					const parent = ref.node.parent?.name;
					const target = linkTarget(doc.sliceString(from, to));
					if (target && parent !== 'Link' && parent !== 'Image') link(from, to, target);
					return;
				}
			}
		}
	});
	return Decoration.set(out, true);

	function link(from: number, to: number, target: string) {
		const attributes: Record<string, string> = { 'data-href': target, title: target };
		if (isActive(from)) attributes.title = tr.desk.ctrlClick(target);
		else attributes['data-live'] = '';
		add(Decoration.mark({ class: 'cm-link', attributes }), from, to);
	}
}

const released = StateEffect.define<null>();

export function livePreview(openLink: (target: string) => void, daily = false): Extension {
	const linkAt = (event: MouseEvent) => {
		const el = event.target instanceof Element ? event.target.closest('.cm-link') : null;
		if (!(el instanceof HTMLElement) || event.button !== 0) return null;
		return 'live' in el.dataset || event.ctrlKey || event.metaKey ? el.dataset.href! : null;
	};

	return ViewPlugin.fromClass(
		class {
			decorations: DecorationSet;
			active: Set<number>;
			// While the mouse button is down the revealed lines stay as they are;
			// otherwise the text would move under the pointer during a selection.
			pressed = false;

			constructor(readonly view: EditorView) {
				this.active = activeLines(view);
				this.decorations = decorate(view, this.active, daily, openLink);
				window.addEventListener('mouseup', this.release);
				window.addEventListener('dragend', this.release);
			}
			release = () => {
				if (!this.pressed) return;
				this.pressed = false;
				this.view.dispatch({ effects: released.of(null) });
			};
			update(update: ViewUpdate) {
				const settled = update.transactions.some((tr) => tr.effects.some((e) => e.is(released)));
				const parsed = syntaxTree(update.startState) !== syntaxTree(update.state);
				if (
					!update.docChanged &&
					!update.viewportChanged &&
					!update.selectionSet &&
					!update.focusChanged &&
					!settled &&
					!parsed
				) {
					return;
				}
				if (!this.pressed || update.docChanged) this.active = activeLines(update.view);
				this.decorations = decorate(update.view, this.active, daily, openLink);
			}
			destroy() {
				window.removeEventListener('mouseup', this.release);
				window.removeEventListener('dragend', this.release);
			}
		},
		{
			decorations: (plugin) => plugin.decorations,
			eventHandlers: {
				mousedown(event) {
					if (linkAt(event)) {
						event.preventDefault();
						return true;
					}
					this.pressed = event.button === 0;
					return false;
				},
				click(event) {
					const target = linkAt(event);
					if (!target) return false;
					event.preventDefault();
					openLink(target);
					return true;
				}
			}
		}
	);
}
