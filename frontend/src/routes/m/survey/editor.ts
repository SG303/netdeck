import { tr } from '#lib/i18n/index.svelte.ts';
import { newId, type Library, type Question, type Topic, type Rule, type Template, type Action } from './model';

export const sections = { get templates() { return tr.survey.templates; }, get topics() { return tr.survey.topics; }, get questions() { return tr.survey.questions; }, get rules() { return tr.survey.rules; }, get knowledge() { return tr.survey.guidance; } };
export type Section = keyof typeof sections;
export const keys = Object.keys(sections) as Section[];
export type Definition = Library[Section][number];
export type Personal = { format_version: string } & Partial<Pick<Library, Section>>;
export type Catalog = { issue?: string; updates: Record<string, string>; standard: Library; personal: Personal; generation: number; revision: number; operators: Record<string, string[]>; states: string[]; relations: Record<string, string> };
export const classifications = { get personal_experience() { return tr.survey.ownExperience; }, get best_practice() { return tr.survey.bestPractice; }, get technical_prerequisite() { return tr.survey.technicalRequirement; }, get vendor_recommendation() { return tr.survey.vendorRecommendation; } };
export const types = { get short_text() { return tr.survey.shortText; }, get long_text() { return tr.survey.longText; }, get boolean() { return tr.survey.yesNo; }, get single_choice() { return tr.survey.singleChoice; }, get multiple_choice() { return tr.survey.multipleChoice; }, get number() { return tr.survey.number; }, get range() { return tr.survey.range; }, get date() { return tr.common.date; }, get document_request() { return tr.survey.document; }, get table() { return tr.survey.table; }, get object_reference() { return tr.survey.roomReference; } };
export const actions: Record<string, string> = { get activate_question() { return tr.survey.showQuestion; }, get require_question() { return tr.survey.makeQuestionMandatory; }, get activate_topic() { return tr.survey.suggestTopic; }, get suggest_depth() { return tr.survey.suggestMoreDepth; }, get show_guidance() { return tr.survey.showGuidance; }, get request_document() { return tr.survey.requestDocument; }, get suggest_task() { return tr.survey.suggestActionItem; }, get raise_finding() { return tr.survey.reportFinding; } };
export const operators: Record<string, string> = { get unknown() { return tr.survey.isUnknown; }, get na() { return tr.survey.doesNotApply; }, get unanswered() { return tr.survey.isOpen; }, get clarify() { return tr.survey.needsClarification; }, get answered() { return tr.survey.isAnswered; }, get equals() { return tr.survey.equals; }, get not_equals() { return tr.survey.doesNotEqual; }, get contains() { return tr.survey.contains; }, get not_contains() { return tr.survey.doesNotContain; }, get starts_with() { return tr.survey.startsWith; }, get less_than() { return tr.survey.lessThan; }, get greater_than() { return tr.survey.greaterThan; }, get between() { return tr.survey.between; }, get before() { return tr.survey.before; }, get after() { return tr.survey.after; }, get overlaps() { return tr.survey.overlaps; }, get above() { return tr.survey.above; }, get below() { return tr.survey.below; }, get row_count() { return tr.survey.numberOfRows; }, get empty() { return tr.survey.isEmpty; }, get non_empty() { return tr.survey.isFilledIn; }, get present() { return tr.survey.available; }, get absent() { return tr.survey.isMissing; }, get outstanding() { return tr.common.pending; }, get available() { return tr.survey.availableLower; } };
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
