// Arranges the server's task rows for the Tasks view (issue #25, decisions 26 and 3a).
// The server finds and places the tasks; this only groups, filters and counts rows.
import { locale, tr } from '#lib/i18n/index.svelte.ts';
import { isoDay } from './format';
import type { Board, BoardEntry, Row } from './model';

export interface Filters {
	customer: string;
	type: string;
	kind: string;
	focus: boolean;
	done: boolean;
	planned: boolean;
}

/** A row ready to show: task rows carry their task note, line rows their host. */
export interface Item {
	row: Row;
	host: BoardEntry;
	task: BoardEntry | null;
	text: string;
	done: boolean;
	starred: boolean;
	/** Checkbox lines from the task note's own body, shown under it. */
	children: Item[];
}

export interface Phase {
	name: string;
	/** Heading line, -1 for "Allgemein"; with `raw` it locates "+ Task". */
	heading: number;
	raw: string;
	items: Item[];
}

/** The server's name for the lines above the first heading. */
const GENERAL = 'Allgemein'; // stays German
export const phaseName = (name: string) => (name === GENERAL ? tr.common.general : name);
export const isGeneral = (name: string) => name === GENERAL;

export interface Group {
	entry: BoardEntry;
	phases: Phase[];
	members: Group[];
}

/** Sorted last and shown as "Ohne Kunde". */
const NO_CUSTOMER = '\u0000';
export const customerName = (customer: string) => (customer === NO_CUSTOMER ? tr.desk.noCustomer : customer);

const byCustomer = (a: string, b: string) =>
	a === NO_CUSTOMER ? 1 : b === NO_CUSTOMER ? -1 : a.localeCompare(b, locale(), { sensitivity: 'base' });

export function entryTitle(entry: BoardEntry): string {
	if (entry.kind !== 'daily' || !entry.date) return entry.title;
	const [y, m, d] = entry.date.split('-');
	return tr.desk.dailyNote(d, m, y);
}

/** Where a task can move: a note, or the daily note of a day (which may not exist yet). */
export interface Target {
	id: string | null;
	day: string | null;
	title: string;
	customer: string;
	project: boolean;
}

/** The same row, also after the list was loaded again. */
export function sameTask(a: Item, b: Item | null): boolean {
	if (!b || a.row.entry !== b.row.entry || a.row.line !== b.row.line) return false;
	return a.row.kind === 'line' ? b.row.kind === 'line' && a.row.raw === b.row.raw : a.task?.id === b.task?.id;
}

/** Finds the row of a task again on the way back to its list. */
export const rowKey = ({ row, task }: Item) => `${row.entry}:${row.line}:${task?.id ?? ''}`;

const customerOf = (item: Item) => (item.task ?? item.host).customer || NO_CUSTOMER;

/** Projects whose grouping is shown: active notes with the project switch on (decision 3a). */
function shownProject(entries: Map<string, BoardEntry>, id: string | null): BoardEntry | null {
	const project = id ? entries.get(id) : undefined;
	return project && project.kind === 'note' && project.project && project.status === 'active' ? project : null;
}

export class Arrangement {
	readonly entries: Map<string, BoardEntry>;
	readonly items: Item[];
	/** Customers to choose from: the other filters apply, the chosen customer stays listed. */
	readonly customers: string[];
	/** Open tasks with a date, earliest first, planned ones included. */
	readonly dated: Item[];
	private readonly byHost = new Map<string, Item[]>();
	private panelRows?: ReturnType<Arrangement['arrangePanel']>;

	constructor(
		readonly board: Board,
		readonly filters: Filters
	) {
		this.entries = new Map(board.entries.map((e) => [e.id, e]));
		const own = new Map<string, Item[]>();
		const top: Item[] = [];
		const dated: Item[] = [];
		const customers = new Set(filters.customer ? [filters.customer] : []);
		for (const row of board.rows) {
			const item = this.item(row);
			if (!item) continue;
			if (this.matches(item)) customers.add(customerOf(item));
			if (row.date && !item.done && this.selected(item) && this.inCustomer(item)) dated.push(item);
			const parent = this.entries.get(row.entry);
			if (row.kind === 'line' && parent?.kind === 'task') {
				own.set(row.entry, [...(own.get(row.entry) ?? []), item]);
			} else top.push(item);
		}
		this.customers = [...customers].sort(byCustomer);
		for (const item of top) if (item.task) item.children = (own.get(item.task.id) ?? []).filter((c) => this.visible(c));
		this.dated = dated.sort((a, b) => a.row.date!.localeCompare(b.row.date!));
		this.items = top.filter((item) => this.visible(item) || item.children.length > 0);
		for (const item of this.items) {
			const list = this.byHost.get(item.host.id);
			if (list) list.push(item);
			else this.byHost.set(item.host.id, [item]);
		}
	}

	private item(row: Row): Item | null {
		const host = this.entries.get(row.entry);
		if (!host) return null;
		if (row.kind === 'line') {
			return { row, host, task: null, text: row.text, done: row.done, starred: row.starred, children: [] };
		}
		const task = this.entries.get(row.task);
		if (!task) return null;
		return { row, host, task, text: task.title, done: task.status === 'done', starred: task.starred, children: [] };
	}

	private visible(item: Item): boolean {
		return this.matches(item) && this.inCustomer(item);
	}

	private inCustomer(item: Item): boolean {
		return !this.filters.customer || customerOf(item) === this.filters.customer;
	}

	/** All filters except the customer. */
	private matches(item: Item): boolean {
		const f = this.filters;
		if (item.done && !f.done) return false;
		if (item.row.group === 'planned' && !f.planned) return false;
		return this.selected(item);
	}

	private selected(item: Item): boolean {
		const f = this.filters;
		if (f.focus && !item.starred) return false;
		if (f.type && item.host.type !== f.type) return false;
		if (f.kind && (item.task ? 'task' : item.host.kind) !== f.kind) return false;
		return true;
	}

	/** Open items of an entry, counting a task note and its own steps. */
	count(items: Item[]): number {
		return items.reduce((n, i) => n + (i.done ? 0 : 1) + i.children.filter((c) => !c.done).length, 0);
	}

	group(entry: BoardEntry, withMembers = true): Group {
		const items = this.byHost.get(entry.id) ?? [];
		const phases: Phase[] = [];
		const general = items.filter((i) => i.row.line < (entry.headings[0]?.line ?? Infinity));
		if (general.length || !entry.headings.length) {
			phases.push({ name: GENERAL, heading: -1, raw: '', items: general });
		}
		entry.headings.forEach((h, index) => {
			const end = entry.headings[index + 1]?.line ?? Infinity;
			phases.push({
				name: h.name,
				heading: h.line,
				raw: h.raw,
				items: items.filter((i) => i.row.line > h.line && i.row.line < end)
			});
		});
		const members = withMembers
			? this.members(entry.id).map((member) => this.group(member, false))
			: [];
		return { entry, phases, members };
	}

	members(projectId: string): BoardEntry[] {
		if (!shownProject(this.entries, projectId)) return [];
		return this.board.entries.filter((e) => e.in_project === projectId && this.hasItems(e.id));
	}

	hasItems(entryId: string): boolean {
		return this.byHost.has(entryId);
	}

	/** Customers with their entries for the panel; members follow their project. */
	panel() {
		return (this.panelRows ??= this.arrangePanel());
	}

	private arrangePanel(): { customer: string; entries: { entry: BoardEntry; member: boolean; open: number }[]; open: number }[] {
		const groups = new Map<string, { entry: BoardEntry; member: boolean; open: number }[]>();
		const listed = this.board.entries.filter((e) => this.hasItems(e.id) || this.members(e.id).length);
		const isMember = (e: BoardEntry) => Boolean(shownProject(this.entries, e.in_project));
		for (const entry of listed) {
			if (isMember(entry) && listed.some((p) => p.id === entry.in_project)) continue;
			const customer = entry.customer || NO_CUSTOMER;
			const rows = groups.get(customer) ?? [];
			rows.push({ entry, member: false, open: this.openOf(entry.id) });
			for (const member of listed.filter((m) => m.in_project === entry.id && isMember(m))) {
				rows.push({ entry: member, member: true, open: this.openOf(member.id) });
			}
			groups.set(customer, rows);
		}
		return [...groups.entries()]
			.sort(([a], [b]) => byCustomer(a, b))
			.map(([customer, entries]) => ({
				customer,
				entries,
				open: entries.reduce((n, e) => n + e.open, 0)
			}));
	}

	openOf(entryId: string): number {
		return this.count(this.byHost.get(entryId) ?? []);
	}

	focus(): Item[] {
		const out: Item[] = [];
		for (const item of this.items) {
			if (item.starred && !item.done) out.push({ ...item, children: [] });
			for (const child of item.children) if (child.starred && !child.done) out.push(child);
		}
		return out;
	}

	/** Today's daily note, then active notes: same customer first, projects first, newest first. */
	targets(item: Item, today = isoDay(new Date())): Target[] {
		const customer = customerOf(item);
		const rank = (e: BoardEntry) => (e.customer === customer ? 0 : 2) + (e.project ? 0 : 1);
		const notes = this.board.entries
			.filter((e) => e.kind === 'note' && e.status === 'active' && e.id !== item.host.id)
			.sort((a, b) => rank(a) - rank(b) || b.modified.localeCompare(a.modified))
			.map(({ id, title, customer, project }) => ({ id, day: null, title, customer, project }));
		const daily = { id: null, day: today, title: tr.desk.todaysDailyNote, customer: '', project: false };
		return item.host.date === today ? notes : [daily, ...notes];
	}

	projects(): BoardEntry[] {
		return this.board.entries.filter(
			(e) => shownProject(this.entries, e.id) && (this.hasItems(e.id) || this.members(e.id).length)
		);
	}

	// A linked task keeps its first reference as its position, even in a different project.
	linkedProject(item: Item): string {
		const id = item.task?.in_project;
		if (!id || id === item.host.id || id === item.host.in_project) return '';
		return shownProject(this.entries, id)?.title ?? '';
	}

	/** Task notes of a project that stand in a note or daily note outside of it. */
	linked(projectId: string): Item[] {
		return this.items.filter(
			({ task, host }) =>
				task?.in_project === projectId && task !== host && host.id !== projectId && host.in_project !== projectId
		);
	}

	projectOpen(group: Group): number {
		return [group, ...group.members].reduce(
			(total, part) => total + this.count(part.phases.flatMap((phase) => phase.items)),
			0
		);
	}

	standalone(): Item[] {
		return this.items.filter(
			({ host }) => !shownProject(this.entries, host.id) && !shownProject(this.entries, host.in_project)
		);
	}

	get open(): number {
		return this.count(this.items);
	}
}
