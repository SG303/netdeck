export const base = '/api/m/survey';
export const states = { prep: 'Vorbereitung', active: 'In Arbeit', pending: 'In Abklärung', closed: 'Abgeschlossen' };
export const depths = { compact: 'Kompakt', standard: 'Standard', detailed: 'Detailliert' };
export const kinds = {
	building: 'Gebäude', floor: 'Stockwerk', room: 'Raum', rack: 'Rack', switch: 'Switch', access_point: 'Access Point',
	device: 'Gerät', interface: 'Schnittstelle', link: 'Verbindung'
};
export const phases = { interview: 'Gespräch', technical: 'Technische Aufnahme', review: 'Nachbearbeitung', all: 'Alle Phasen' };
export const categories = { current_state: 'IST', target_state: 'SOLL', constraint: 'Vorgabe' };
export const disclosures = { customer: 'Kundenbericht', internal: 'Nur intern', review: 'Vor Export prüfen' };
export type Margins = { ports: number; poe: number; space: number };
export type Plan = { margins: Margins; growth: number; population: string; managed: string; nac_count: number | null; managed_count: number | null; license_model: string; per_license: number };
export type Correction = { value: number; reason: string };
export type Details = {
	[key: string]: string | number | boolean | Record<string, Correction> | undefined; corrections?: Record<string, Correction>;
	action?: string; split_group?: string; strategy?: string; notes?: string; manufacturer?: string; model?: string; serial?: string; software?: string
};
export type Item = { parent: string | null; quantity: number; details: Details; site: string; kind: keyof typeof kinds; name: string; rack: string | null; fibers: string[] };
export type Depth = keyof typeof depths;
export type Scope = {
	topics: string[]; expanded: string[]; overrides: Record<string, Depth>; depth: Depth;
	current: string[]; target: string[]; include: string[]; exclude: string[];
};
export type Position = { inventory?: boolean; view: keyof typeof phases; topic: string; question: string; context: string };
export type Fields = {
	review_import: boolean; summary: string;
	name: string; customer: string; contacts: string; appointment: string | null;
	goals: string; constraints: string; notes: string; status: keyof typeof states;
	plan: Plan; scope: Scope; template: string; position: Position;
};
export type Summary = Pick<Fields, 'name' | 'customer' | 'appointment' | 'status'> & { id: number; generation: number; revision: number; updated: string };
export type Choice = { id: string; label: string };
export type Column = Choice & { type: string; choices?: Choice[]; minimum?: number };
export type Question = {
	version: number; importance: string; vendors: { current: string[]; target: string[] };
	id: string; title: string; topic: string; domain: string; depth: Depth; required: boolean;
	scope: 'project' | 'site' | 'object'; object_type?: keyof typeof kinds;
	category: keyof typeof categories; phase: keyof typeof phases; visibility: keyof typeof disclosures;
	guidance?: string; sources: string[]; knowledge: string[]; activation?: string; planning_critical: boolean;
	answer: { type: string; allow_unknown?: boolean; object_type?: string; choices?: Choice[]; columns?: Column[]; unit?: string; minimum?: number; exclusive_choices?: string[] };
};
export type Template = { id: string; name: string; description: string; agenda: string[]; checklist?: string[]; topics: string[]; depth: Depth; depth_overrides: Record<string, Depth>; vendor_topics: string[] };
export type Topic = { id: string; title: string; domain: string; vendor?: string };
export type Condition = { question: string; operator: string; value?: string | boolean | number | string[] | number[] };
export type Action = { type: string; target?: string; apply_to?: string; requires_acceptance?: boolean; target_depth?: Depth; severity?: string; message?: string; title?: string };
export type Rule = { id: string; name: string; version: number; scope: Question['scope']; match: 'all' | 'any'; aggregation: string; conditions: Condition[]; actions: Action[] };
export type Library = {
	rules: Rule[];
	changelog: { version: string; summary: string; date: string }[];
	metadata: { origins: Record<string, string>; content_version: string };
	questions: Question[]; topics: Topic[]; templates: Template[]; domains: Topic[];
	knowledge: { version: number; id: string; title: string; text: string; classification: string; sources: string[] }[];
	sources: { id: string; title: string; publisher: string; checked_on: string; url: string }[];
};
export type TableRow = Record<string, string | number>;
export type Value = string | boolean | number | string[] | (number | null)[] | TableRow[] | null;
export type Answer = {
	state: 'unanswered' | 'answered' | 'na' | 'unknown' | 'clarify'; value: Value;
	comment: string; later: boolean; visibility: keyof typeof disclosures | null;
	origin: string; priority: string;
};
export const empty: Answer = { state: 'unanswered', value: null, comment: '', later: false, visibility: null, origin: '', priority: '' };
export const statuses = { open: 'Offen', investigating: 'In Abklärung', resolved: 'Erledigt', accepted: 'Bewusst akzeptiert', na: 'Nicht zutreffend' };
export const owners = { customer: 'Kunde', internal: 'Intern', vendor: 'Hersteller', third_party: 'Drittpartei' };
export type Review = { status: keyof typeof statuses | 'dismissed'; reason: string };
export type Task = {
	approved?: boolean;
	context: string; question: string; description: string; suggestion: string | null; owner: keyof typeof owners;
	priority: 'high' | 'normal' | 'low'; contact: string; due: string | null; status: 'open' | 'investigating' | 'resolved' | 'na'; outcome: string;
};
export function newTask(key: string, description = '', suggestion: string | null = null): Task {
	const [context, question] = key.split(':');
	return { context, question, description, suggestion, owner: 'internal', priority: 'normal', contact: '', due: null, status: 'open', outcome: '' };
}
export type Reason = { rule: string; title: string; inputs: string[] };
export type Entry = { id: string; context: string; reasons: Reason[] } & (
	{ type: 'raise_finding'; severity: 'warning' | 'conflict'; message: string; next: string } |
	{ type: 'activate_topic' | 'suggest_depth'; target: string; target_depth?: Depth } |
	{ type: 'show_guidance'; target: string } |
	{ type: 'suggest_task'; title: string }
);
export type Photo = { target: string; caption: string; rotation: number; approved: boolean; position: number };
export type Metric = { key: string; title: string; unit: string; base: number | null; source: string; growth: number; grown: number | null; margin: number; calculated: number | null; needed: number | null; available: number | null; delta: number | null; reason: string };
export type Rack = { failure?: { available: number; needed: number } | null; metrics: Metric[]; warnings: string[]; additional: number; endpoints: { id: string; name: string; quantity: number; watts: number | null }[] };
export type Sizing = {
	racks: Record<string, Rack>; nac: number | null; managed: number | null; licenses: number | null; equipment: number; links: number;
	optics: { type: string; supply: string; count: number }[]; gaps: { context: string; side: string }[]; common_paths: string[][];
};
export type Data = {
	photos: Record<string, Photo>;
	fields: Fields; sites: Record<string, string>; objects: Record<string, Item>;
	answers: Record<string, Answer>; reviews: Record<string, Review>; tasks: Record<string, Task>
};
export type Row = { id: string; context: string; source: string; done: boolean; pending: boolean; required: boolean; reasons: Reason[] };
export type Evaluation = { sizing: Sizing; active: string[]; shared: Row[]; rows: Row[]; done: number; total: number; required: number; later: number; entries: Entry[] };
export type Saved = { promotable: string[]; generation: number; revision: number; library: Library; data: Data; evaluation: Evaluation };

export function newId() {
	return Array.from(crypto.getRandomValues(new Uint8Array(16)), v => v.toString(16).padStart(2, '0')).join('');
}
export function toggle(items: string[], id: string) {
	return items.includes(id) ? items.filter(v => v !== id) : [...items, id];
}
export function label(data: Data, id: string) {
	const object = data.objects[id];
	if (object) return data.sites[object.site] + ' · ' + object.name;
	return data.sites[id] ?? 'Projekt';
}
export function errorText(e: unknown) {
	return e instanceof Error ? e.message : 'Speichern fehlgeschlagen.';
}

// A patch replaces only changed fields or records. Null removes a site override.
export function changes(before: Data, after: Data) {
	const patch: Record<string, Record<string, unknown>> = {};
	for (const group of ['fields', 'sites', 'objects', 'answers', 'reviews', 'tasks', 'photos'] as const) {
		const old: Record<string, unknown> = before[group], now: Record<string, unknown> = after[group];
		for (const key of new Set([...Object.keys(old), ...Object.keys(now)])) {
			if (JSON.stringify(old[key]) !== JSON.stringify(now[key])) {
				(patch[group] ??= {})[key] = now[key] ?? null;
			}
		}
	}
	return patch;
}

export function merge(before: Data, local: Data, remote: Data) {
	const combined = structuredClone(remote);
	for (const [group, patch] of Object.entries(changes(before, local))) {
		const target: Record<string, unknown> = combined[group as keyof Data];
		for (const [key, value] of Object.entries(patch)) {
			if (group !== 'fields' && value === null) delete target[key];
			else target[key] = value;
		}
	}
	// A remote ad hoc question also updates scope. A concurrent local depth or
	// topic edit should not remove a question the local tab has never seen.
	const scope = combined.fields.scope;
	const additions = remote.fields.scope.include.filter(id => id.startsWith('personal.questions.') &&
		!before.fields.scope.include.includes(id) && !scope.include.includes(id) && !scope.exclude.includes(id));
	if (additions.length) combined.fields.scope = { ...scope, include: [...scope.include, ...additions] };
	return combined;
}
