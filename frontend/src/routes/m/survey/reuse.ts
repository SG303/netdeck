import { tr } from '#lib/i18n/index.svelte.ts';
import { kinds, label, type Saved, type Item, type Question, type Answer, type Value, type Data } from './model';
import { parent } from './inventory';

export const groups = { get fields() { return tr.survey.requirements; }, get sites() { return tr.survey.sites; }, get objects() { return tr.survey.infrastructure; }, get answers() { return tr.common.responding; }, get photos() { return tr.survey.photos; } };
export type Group = keyof typeof groups;
export type Selection = Record<Group, string[]>;
export type Reuse = Selection & { source: number; revision: number; generation: number };
export function emptySelection(): Selection { return { fields: [], sites: [], objects: [], answers: [], photos: [] }; }
export function withDependencies(data: Data, pick: Selection) {
	const included = structuredClone(pick);
	function need(id: string) {
		if (data.sites[id] && !included.sites.includes(id)) included.sites.push(id);
		const o = data.objects[id];
		if (!o || included.objects.includes(id)) return;
		included.objects.push(id);
		need(parent(o));
		for (const ref of [o.details.a, o.details.b]) if (typeof ref === 'string') need(ref);
	}
	included.objects = [];
	for (const id of pick.objects) need(id);
	for (const key of pick.answers) {
		need(key.split(':')[0]);
		const value = data.answers[key]?.value;
		if (typeof value === 'string' && data.objects[value]?.kind === 'room') need(value);
	}
	for (const id of pick.photos) {
		const [type, context] = data.photos[id].target.split(':');
		if (['question', 'object', 'site'].includes(type)) need(context);
	}
	return included;
}
function description(o: Item, data: Data) {
	const d = o.details;
	const info = [o.quantity + ' × ' + kinds[o.kind], d.manufacturer, d.model, d.serial];
	if (o.kind === 'link') {
		for (const side of ['a', 'b']) {
			const key = d[side];
			if (typeof key === 'string') info.push(side.toUpperCase() + ' · ' + label(data, key));
		}
	}
	const labels: Record<string, string> = { ports: tr.survey.ports, used: tr.survey.used2, capacity: tr.survey.portsAvailable, budget: tr.survey.poeBudgetW, demand: tr.survey.baseDemand, units: tr.survey.u, poe: tr.survey.poeW, connections: tr.survey.connections2, path: tr.survey.cableRoute2, media: tr.survey.medium, speed: tr.survey.speed };
	for (const [k, name] of Object.entries(labels)) {
		const value = d[k];
		if (typeof value === 'string' || typeof value === 'number') info.push(name + ' ' + value);
	}
	return info.filter(Boolean).join(' · ');
}
function display(a: Answer, q: Question, data: Data) {
	if (a.state === 'unknown') return tr.survey.unknown;
	if (a.state === 'na') return tr.survey.notApplicable;
	if (a.state === 'clarify') return tr.survey.clarify;
	function value(v: Value): string {
		if (typeof v === 'boolean') return v ? tr.survey.yes : tr.survey.no;
		if (Array.isArray(v)) return v.map(v => v && typeof v === 'object' ? Object.entries(v).map(([k, x]) => {
			const col = q.answer.columns?.find(c => c.id === k);
			return (col?.label ?? k) + ' ' + (col?.choices?.find(c => c.id === x)?.label ?? x);
		}).join(', ') : value(v)).join(' · ');
		if (q.answer.type === 'document_request') return v === 'available' ? tr.survey.available2 : tr.common.pending2;
		if (q.answer.type === 'object_reference') return data.objects[String(v)]?.name ?? tr.common.open;
		return q.answer.choices?.find(c => c.id === v)?.label ?? String(v ?? '');
	}
	return value(a.value) + ' ' + (q.answer.unit ?? '');
}
export function choices(source: Saved, target = source.library) {
	const { data, library } = source;
	const qs = Object.fromEntries(library.questions.map(q => [q.id, q]));
	const targets = Object.fromEntries(target.questions.map(q => [q.id, q]));
	function compatible(id: string) {
		const a = qs[id], b = targets[id];
		return !!b && a.scope === b.scope && a.object_type === b.object_type && a.answer.type === b.answer.type && a.answer.unit === b.answer.unit;
	}
	// A shortened table or list still fits when the answer uses only what remains.
	function fits(id: string, value: Value) {
		const { columns, choices } = targets[id].answer;
		if (columns && Array.isArray(value)) return value.every(row => row && typeof row === 'object' && Object.keys(row).every(k => columns.some(c => c.id === k)));
		return !choices || [value].flat().every(v => v == null || choices.some(c => c.id === v));
	}
	const result: Record<Group, { id: string; title: string; info: string; invalid?: boolean }[]> = {
		fields: [{ id: 'goals', title: tr.survey.goals, info: data.fields.goals }, { id: 'constraints', title: tr.survey.constraints, info: data.fields.constraints }].filter(x => x.info),
		sites: Object.entries(data.sites).map(([id, title]) => ({ id, title, info: '' })),
		objects: Object.entries(data.objects).map(([id, o]) => ({ id, title: label(data, id), info: description(o, data) })),
		answers: Object.entries(data.answers).filter(([, a]) => a.state !== 'unanswered').map(([id, a]) => {
			const [ctx, key] = id.split(':');
			return { id, title: label(data, ctx) + ' · ' + qs[key].title, info: display(a, qs[key], data), invalid: !compatible(key) || !fits(key, a.value) };
		}),
		photos: Object.entries(data.photos).map(([id, p]) => {
			const [kind, key, qid] = p.target.split(':');
			const topic = library.topics.find(t => t.id === key);
			return {
				id, title: kind === 'topic' ? topic?.title ?? tr.survey.topic2 : label(data, key) + (qid ? ' · ' + qs[qid].title : ''), info: p.caption,
				invalid: kind === 'question' ? !compatible(qid) : kind === 'topic' && !target.topics.some(t => t.id === key)
			};
		})
	};
	return result;
}
