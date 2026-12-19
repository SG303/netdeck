// Shapes of the Desk API and the labels shown for them.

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
	body: string;
}

export interface Entry extends Fields {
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

export const KIND: Record<Kind, string> = { note: 'Notiz', task: 'Task-Notiz', daily: 'Tagesnotiz' };

export const STATUS: Record<string, string> = {
	active: 'Aktiv',
	closed: 'Abgeschlossen',
	open: 'Offen',
	waiting: 'Wartend',
	done: 'Erledigt'
};

export const NOTE_STATUSES = ['active', 'closed'];

/** Fields sent with a save, in the order the server compares them. */
export function fieldsOf(entry: Fields): Fields {
	const { title, type, customer, ticket, person, status, project, in_project, body } = entry;
	return { title, type, customer, ticket, person, status, project, in_project, body };
}

/** Markdown link to an entry; brackets and backslashes in the title are escaped. */
export function linkMarkdown(choice: Pick<LinkChoice, 'id' | 'title'>): string {
	return `[${choice.title.replace(/[\\[\]]/g, '\\$&')}](desk:${choice.id})`;
}

/** Identifies this tab in live events, so it can skip its own changes (decision 18). */
// getRandomValues also works over plain HTTP (the LAN test instance), randomUUID does not.
export const CLIENT = Array.from(crypto.getRandomValues(new Uint8Array(12)), (b) =>
	b.toString(16).padStart(2, '0')
).join('');
