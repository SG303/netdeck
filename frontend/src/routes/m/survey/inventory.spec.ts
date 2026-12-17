import { expect, test } from 'vitest';
import { blank, duplicate, split } from './inventory';
import { empty, type Data } from './model';

function stock(): Data {
	const data: Data = { photos: {}, sites: { site: 'Nord' }, objects: {}, answers: {}, tasks: {}, reviews: {}, fields: {} as Data['fields'] };
	data.objects.rack = { ...blank('site', 'rack', 'site', {}), name: 'A' };
	data.objects.switch = { ...blank('site', 'switch', 'rack', data.objects), name: 'SW', quantity: 5, details: { ports: 24 } };
	return data;
}

test('splitting preserves the equipment and port totals without mutating the source', () => {
	const data = stock();
	const { objects, next } = split(data, 'switch', 1);
	expect(objects[next].quantity).toBe(1);
	expect(objects.switch.quantity).toBe(4);
	expect(objects[next].rack).toBe('rack');
	expect(objects[next].details.split_group).toBe('switch');
	expect(objects.switch.details.split_group).toBe('switch');
	expect(data.objects.switch.quantity).toBe(5);
	expect(Object.values(objects).reduce((sum, o) => sum + o.quantity * Number(o.details.ports ?? 0), 0)).toBe(120);
	expect(() => split(data, 'switch', 5)).toThrow();
});

test('a site copy owns a separate tree and never inherits serial numbers', () => {
	const data = stock();
	data.objects.switch.quantity = 1;
	data.objects.switch.details.serial = 'Example';
	const { objects, next } = duplicate(data, 'site');
	const copy = Object.values(objects).find(o => o.site === next && o.kind === 'switch')!;
	expect(copy.details.serial).toBeUndefined();
	expect(objects[copy.rack!].site).toBe(next);
	expect(copy.rack).not.toBe('rack');
});

test('splitting a PoE group keeps confirmed triggers with per-switch budgets', () => {
	const data = stock();
	const ids = ['lan.resilience.power', 'power.poe.shed', 'power.poe.budget', 'power.poe.survive', 'power.poe.reserve'];
	const rows = ids.map(id => ({ id, context: 'switch', pending: id.endsWith('reserve'), source: 'switch', required: false, done: true, reasons: [] }));
	for (const id of ids) data.answers['switch:' + id] = { ...empty, state: 'answered', value: id.endsWith('power') || id.endsWith('shed') ? true : 120 };
	const { answers, next } = split(data, 'switch', 1, rows);
	for (const id of ids.slice(0, 4)) expect(answers[next + ':' + id]).toEqual(data.answers['switch:' + id]);
	expect(answers[next + ':power.poe.reserve']).toBeUndefined();
});

test('a split retains active unresolved PoE states', () => {
	const data = stock();
	const id = 'power.poe.survive';
	data.answers['switch:' + id] = { ...empty, state: 'unknown' };
	const { next, answers } = split(data, 'switch', 2, [{ id, context: 'switch', pending: false, source: 'switch', required: false, done: false, reasons: [] }]);
	expect(answers[next + ':' + id]?.state).toBe('unknown');
});
