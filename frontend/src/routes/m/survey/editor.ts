import { newId, type Library, type Question, type Topic, type Rule, type Template, type Action } from './model';

export const sections = { templates: 'Vorlagen', topics: 'Themen', questions: 'Fragen', rules: 'Regeln', knowledge: 'Fachhinweise' };
export type Section = keyof typeof sections;
export const keys = Object.keys(sections) as Section[];
export type Definition = Library[Section][number];
export type Personal = { format_version: string } & Partial<Pick<Library, Section>>;
export type Catalog = { issue?: string; updates: Record<string, string>; standard: Library; personal: Personal; generation: number; revision: number; operators: Record<string, string[]>; states: string[]; relations: Record<string, string> };
export const classifications = { personal_experience: 'Eigene Erfahrung', best_practice: 'Bewährte Praxis', technical_prerequisite: 'Technische Voraussetzung', vendor_recommendation: 'Herstellerempfehlung' };
export const types = { short_text: 'Kurztext', long_text: 'Langtext', boolean: 'Ja / Nein', single_choice: 'Einfachauswahl', multiple_choice: 'Mehrfachauswahl', number: 'Zahl', range: 'Bereich', date: 'Datum', document_request: 'Dokument', table: 'Tabelle', object_reference: 'Raumverweis' };
export const actions: Record<string, string> = { activate_question: 'Frage einblenden', require_question: 'Frage verpflichtend machen', activate_topic: 'Thema vorschlagen', suggest_depth: 'Vertiefung vorschlagen', show_guidance: 'Fachhinweis anzeigen', request_document: 'Dokument anfordern', suggest_task: 'Pendenz vorschlagen', raise_finding: 'Befund melden' };
export const operators: Record<string, string> = { unknown: 'ist unbekannt', na: 'trifft nicht zu', unanswered: 'ist offen', clarify: 'ist abzuklären', answered: 'ist beantwortet', equals: 'ist gleich', not_equals: 'ist ungleich', contains: 'enthält', not_contains: 'enthält nicht', starts_with: 'beginnt mit', less_than: 'kleiner als', greater_than: 'grösser als', between: 'zwischen', before: 'vor', after: 'nach', overlaps: 'überlappt', above: 'oberhalb', below: 'unterhalb', row_count: 'Anzahl Zeilen', empty: 'ist leer', non_empty: 'ist gefüllt', present: 'vorhanden', absent: 'fehlt', outstanding: 'ausstehend', available: 'verfügbar' };
export function title(d: Definition) { return 'name' in d ? d.name : d.title; }
export function merged(standard: Library, personal: Personal) {
	const lib = structuredClone(standard);
	for (const k of keys) {
		const target: Definition[] = lib[k];
		for (const item of structuredClone(personal[k] ?? [])) {
			const i = target.findIndex(x => x.id === item.id);
			if (i < 0) target.push(item); else target[i] = item;
		}
	}
	return lib;
}
export function newQuestion(topic: Topic): Question {
	return { id: 'personal.questions.' + newId(), title: '', domain: topic.domain, topic: topic.id, scope: 'project', category: 'target_state', depth: 'compact', phase: 'interview', required: false, planning_critical: false, importance: 'normal', version: 1, visibility: 'review', sources: [], knowledge: [], vendors: { current: [], target: [] }, answer: { type: 'short_text', allow_unknown: true } };
}
export function blank(section: Section, lib: Library): Definition {
	const id = 'personal.' + section + '.' + newId();
	const topic = lib.topics.find(t => !t.vendor)!;
	const q = lib.questions.find(q => q.phase === 'interview' && !q.activation && q.scope === 'project')!;
	switch (section) {
		case 'questions': return newQuestion(topic);
		case 'templates': return { id, name: '', description: '', depth: 'standard', depth_overrides: {}, topics: [], agenda: [], vendor_topics: [] };
		case 'rules': return { id, name: '', version: 1, match: 'all', aggregation: 'local', scope: 'project', conditions: [{ question: q.id, operator: 'answered' }], actions: [action('suggest_task', lib)] };
		case 'topics': return { id, title: '', domain: topic.domain };
		case 'knowledge': return { id, title: '', text: '', version: 1, classification: 'personal_experience', sources: [] };
	}
}
export function action(type: string, lib: Library): Action {
	if (type === 'suggest_task') return { type, title: '', requires_acceptance: true };
	if (type === 'raise_finding') return { type, severity: 'warning', message: '' };
	if (type === 'activate_topic' || type === 'suggest_depth') return { type, target: lib.topics[0].id, requires_acceptance: true, ...(type === 'suggest_depth' ? { target_depth: 'detailed' as const } : {}) };
	if (type === 'show_guidance') return { type, target: lib.knowledge[0].id };
	return { type, target: lib.questions.find(q => type !== 'request_document' || q.answer.type === 'document_request')?.id };
}
export function relate(r: Rule, lib: Library, relations: Record<string, string>) {
	const driver = r.conditions.map(c => lib.questions.find(q => q.id === c.question)).find(q => q && q.scope !== 'project');
	r.scope = driver?.scope ?? 'project';
	if (r.scope === 'project') r.aggregation = 'local';
	for (const a of r.actions) {
		const q = lib.questions.find(q => q.id === a.target);
		if (!q) continue;
		const pair = r.scope === 'object' && q.scope === 'object' ? driver?.object_type + ':' + q.object_type : r.scope + ':' + q.scope;
		if (relations[pair]) a.apply_to = relations[pair]; else delete a.apply_to;
	}
}
export function addToTemplate(t: Template, q: Question) {
	if (!t.topics.includes(q.topic)) t.topics.push(q.topic);
	const rank = ['compact', 'standard', 'detailed'];
	if (rank.indexOf(t.depth_overrides[q.topic] ?? t.depth) < rank.indexOf(q.depth)) t.depth_overrides[q.topic] = q.depth;
	if (q.phase === 'interview') t.agenda.push(q.id);
	else (t.checklist ??= []).push(q.id);
}
