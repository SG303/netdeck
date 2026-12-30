// Shapes of the Desk API and the labels shown for them.
import { tr } from '#lib/i18n/index.svelte.ts';

export type Kind = 'note' | 'task' | 'daily';

export interface Fields {
	title: string;
	type: string;
	customer: string;
	ticket: string;
	person: string;
	status: string;
	project: boolean;
	in_project: string | null;
	starred: boolean;
	follow_up: string | null;
	body: string;
}

export interface Entry extends Fields {
	date: string | null;
	id: string;
	kind: Kind;
	revision: number;
	created: string;
	modified: string;
	members: { id: string; kind: Kind; title: string; modified: string }[];
	parent: { id: string; title: string; shown: boolean } | null;
}

export interface Segment {
	text: string;
	hit: boolean;
}

export interface ListItem {
	id: string;
	kind: Kind;
	title: string;
	type: string;
	customer: string;
	ticket: string;
	status: string;
	project: boolean;
	in_project: string | null;
	date: string | null;
	modified: string;
	excerpt: Segment[];
	title_marks: Segment[];
}

export interface Project {
	id: string;
	title: string;
	customer: string;
	ticket: string;
}

export interface LinkChoice {
	id: string;
	kind: Kind;
	title: string;
	customer: string;
}

export interface DeskSettings {
	types: string[];
	vim: boolean;
}

export const KIND: Record<Kind, string> = { get note() { return tr.desk.note; }, get task() { return tr.desk.taskNote; }, get daily() { return tr.common.dailyNote; } };

/** Filter choices for the kind of an entry. */
export const KINDS = [
	{ value: 'note', get label() { return tr.common.notes; } },
	{ value: 'task', get label() { return tr.desk.taskNotes; } },
	{ value: 'daily', get label() { return tr.desk.dailyNotes; } }
];

export const STATUS: Record<string, string> = {
	get active() { return tr.desk.active; },
	get closed() { return tr.common.closed; },
	get open() { return tr.common.open; },
	get waiting() { return tr.desk.waiting; },
	get done() { return tr.common.done; }
};

export const STATUSES: Record<'note' | 'task', string[]> = {
	note: ['active', 'closed'],
	task: ['open', 'waiting', 'done']
};

/** One entry as the Tasks view sees it. */
export interface BoardEntry {
	id: string;
	kind: Kind;
	title: string;
	type: string;
	customer: string;
	ticket: string;
	person: string;
	status: string;
	project: boolean;
	in_project: string | null;
	starred: boolean;
	follow_up: string | null;
	date: string | null;
	revision: number;
	created: string;
	modified: string;
	headings: { line: number; raw: string; name: string }[];
}

/** A checkbox line, or a task note at its place (decision 11a). */
export type Row = {
	entry: string;
	line: number;
	phase: string;
	/** From this day on the task is due; until then it stays hidden unless starred. */
	date: string | null;
	/** Days since the task last changed. */
	days: number;
	group: 'due' | 'focus' | 'stale' | 'open' | 'planned' | 'done';
} & (
	| { kind: 'line'; raw: string; text: string; done: boolean; starred: boolean; /** Day of the last text change. */ since: string }
	| { kind: 'task'; task: string }
);

export interface Progress {
	phases: { name: string; done: number; total: number }[];
	done: number;
	total: number;
	/** Open tasks of the project outside its own note. */
	related: number;
}

export interface Board {
	entries: BoardEntry[];
	rows: Row[];
	progress: Record<string, Progress>;
}

/** Fields sent with a save, in the order the server compares them. */
export function fieldsOf(entry: Fields): Fields {
	const { title, type, customer, ticket, person, status, project, in_project, starred, follow_up, body } = entry;
	return { title, type, customer, ticket, person, status, project, in_project, starred, follow_up, body };
}

const escaped = (title: string) => title.replace(/[\\[\]]/g, '\\$&');

/** Markdown link to an entry; brackets and backslashes in the title are escaped. */
export function linkMarkdown(choice: Pick<LinkChoice, 'id' | 'title'>): string {
	return `[${escaped(choice.title)}](desk:${choice.id})`;
}

/** Shows a sketch in a note. The title is for readers of the Markdown; Desk shows the current one. */
export function sketchMarkdown(sketch: { id: string; title: string }): string {
	return `![${escaped(sketch.title || tr.common.sketch)}](sketch:${sketch.id})`;
}

/** Identifies this tab in live events, so it can skip its own changes (decision 18). */
// getRandomValues also works over plain HTTP (the LAN test instance), randomUUID does not.
export const CLIENT = Array.from(crypto.getRandomValues(new Uint8Array(12)), (b) =>
	b.toString(16).padStart(2, '0')
).join('');
