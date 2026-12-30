import { tr } from '#lib/i18n/index.svelte.ts';
import { kinds, newId, type Row, type Data, type Item } from './model';

export const equipment = ['switch', 'access_point', 'device'];
export const locations = ['building', 'floor', 'room', 'rack'];
export const physicalKinds = Object.keys(kinds) as Item['kind'][];
export function parent(item: Item) { return item.rack ?? item.parent ?? item.site; }
export function blank(site: string, kind: Item['kind'], under: string, objects: Data['objects']): Item {
	const rack = objects[under]?.kind === 'rack' && equipment.includes(kind);
	return { name: '', site, kind, rack: rack ? under : null, parent: rack || site === under ? null : under, quantity: 1, details: {}, fibers: [] };
}
export function canContain(container: Item['kind'], kind: Item['kind']) {
	if (locations.includes(container)) return !locations.includes(kind) || locations.indexOf(kind) > locations.indexOf(container);
	return equipment.includes(container) && kind === 'interface';
}
export function tree(data: Data) {
	const children: Record<string, string[]> = {};
	for (const [id, item] of Object.entries(data.objects)) {
		(children[parent(item)] ??= []).push(id);
	}
	return children;
}

export function split(data: Data, id: string, count: number, rows: Row[] = []) {
	const original = data.objects[id];
	if (!Number.isInteger(count) || count < 1 || count >= original.quantity) throw Error(tr.survey.invalidQuantity);
	const next = newId();
	const details = { ...original.details, split_group: original.details.split_group ?? id };
	const objects: Data['objects'] = {
		...data.objects,
		[id]: { ...original, details, quantity: original.quantity - count },
		[next]: { ...original, details, quantity: count, name: tr.survey.partName(original.name.slice(0, 170)) },
	};
	// Only per-unit answers travel to the new group. External links and photos stay put.
	objects[next].fibers = [];
	const answers = { ...data.answers };
	for (const q of ['lan.resilience.power', 'power.poe.shed', 'power.poe.budget', 'power.poe.survive', 'power.poe.reserve']) {
		const key = id + ':' + q;
		const answer = answers[key];
		if (answer && answer.state !== 'unanswered' && rows.some(r => r.context === id && r.id === q && !r.pending)) {
			answers[next + ':' + q] = { ...answer };
		}
	}
	return { objects, answers, next };
}

export function duplicate(data: Data, root: string) {
	const children = tree(data);
	const ids: Record<string, string> = {};
	function collect(id: string) {
		ids[id] = newId();
		for (const child of children[id] ?? []) collect(child);
	}
	collect(root);
	const sites = { ...data.sites };
	const objects = { ...data.objects };
	if (sites[root]) sites[ids[root]] = tr.survey.copyName(sites[root].slice(0, 171));
	for (const [id, target] of Object.entries(ids)) {
		const item = data.objects[id];
		if (!item) continue;
		const details = { ...item.details };
		delete details.serial;
		if (typeof details.split_group === 'string') details.split_group = ids[details.split_group];
		for (const end of ['a', 'b']) {
			const ref = details[end];
			if (typeof ref === 'string') details[end] = ids[ref];
		}
		objects[target] = {
			...item, details, name: id === root ? tr.survey.copyName(item.name.slice(0, 171)) : item.name,
			site: ids[item.site] ?? item.site, rack: item.rack ? (ids[item.rack] ?? item.rack) : null,
			parent: item.parent ? (ids[item.parent] ?? item.parent) : null,
			fibers: item.fibers.map(k => ids[k]).filter(Boolean)
		};
	}
	return { sites, objects, next: ids[root] };
}

export const actions: Record<string, string> = { get open() { return tr.survey.undecided; }, get reuse() { return tr.survey.keepUsing; }, get replace() { return tr.survey.replace; }, get expand() { return tr.survey.extend; }, get remove() { return tr.common.remove; } };
export const supplies: Record<string, string> = { get open() { return tr.common.open; }, get reuse() { return tr.survey.existing; }, get customer() { return tr.common.customer; }, get new() { return tr.survey.new2; } };
