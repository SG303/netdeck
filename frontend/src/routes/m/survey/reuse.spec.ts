import { expect, it } from 'vitest';
import type { Saved } from './model';
import { choices } from './reuse';

it('offers answers only when the target question still has their columns and options', () => {
	const catalog = (columns: string[], options: string[]) => ({
		topics: [], questions: [
			{ id: 'table', title: 'Table?', scope: 'project', answer: { type: 'table', columns: columns.map(id => ({ id, label: id })) } },
			{ id: 'list', title: 'List?', scope: 'project', answer: { type: 'multiple_choice', choices: options.map(id => ({ id, label: id })) } }
		]
	});
	const invalid = (row: object, list: string[]) => {
		const answers = { 'project:table': { state: 'answered', value: [row] }, 'project:list': { state: 'answered', value: list } };
		const source = { library: catalog(['a', 'b'], ['x', 'y']), data: { fields: {}, sites: {}, objects: {}, photos: {}, answers } } as unknown as Saved;
		return choices(source, catalog(['a'], ['x']) as unknown as Saved['library']).answers.map(v => v.invalid);
	};
	expect(invalid({ a: '1' }, ['x'])).toEqual([false, false]);
	expect(invalid({ a: '1', b: '2' }, ['x', 'y'])).toEqual([true, true]);
});
