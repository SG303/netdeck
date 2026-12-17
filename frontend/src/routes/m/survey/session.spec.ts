import { afterEach, expect, test, vi } from 'vitest';
import { api } from '#lib/api.ts';
import { merge, newTask, type Saved } from './model';
import { Session } from './session.svelte';

afterEach(() => vi.restoreAllMocks());

function initial() {
	return {
		generation: 0, revision: 1, library: {}, promotable: [],
		data: { fields: { scope: { include: [], exclude: [], depth: 'compact' } }, answers: {}, tasks: {}, reviews: {}, objects: {}, sites: {}, photos: {} },
		evaluation: { entries: [{ id: 'advisor', type: 'suggest_task', reasons: [{ inputs: ['b:q'] }] }] }
	} as unknown as Saved;
}

test('a local scope edit keeps project questions added by a second tab', () => {
	const before = initial().data, local = initial().data, remote = initial().data;
	local.fields.scope.depth = 'standard';
	remote.fields.scope.include = ['personal.questions.example'];
	expect(merge(before, local, remote).fields.scope).toMatchObject({ depth: 'standard', include: ['personal.questions.example'] });
});

test('a suggestion still active elsewhere does not block a typed task', async () => {
	const saved = initial();
	const patch = vi.spyOn(api, 'patch').mockResolvedValue({ revision: 2, evaluation: saved.evaluation, reviews: {} });
	const session = new Session('1', saved);
	session.task('task', newTask('a:q', 'Typed task', 'advisor'));
	await session.flush();
	expect(patch.mock.calls[0][1]).toMatchObject({ tasks: { task: { description: 'Typed task', suggestion: null } } });
});

test('a queued confirmation runs before a decision on the previous facts', async () => {
	const saved = initial();
	const patch = vi.spyOn(api, 'patch')
		.mockResolvedValueOnce({ revision: 2, evaluation: saved.evaluation, reviews: {} })
		.mockResolvedValueOnce({ revision: 3, evaluation: { entries: [] }, reviews: {} });
	const session = new Session('1', saved);
	session.fields({ notes: 'First' });
	const saving = session.flush();
	session.confirm('b:q');
	session.review('advisor', 'accepted');
	await saving;
	expect(patch.mock.calls[1][1]).toMatchObject({ confirm: ['b:q'] });
	expect(patch.mock.calls[1][1]).not.toHaveProperty('reviews');
	expect(session.pending).toBe(false);
});

test('only a successful promotion removes the question from the session', async () => {
	const saved = initial();
	saved.promotable = ['first', 'second'];
	const session = new Session('1', saved);
	vi.spyOn(api, 'post').mockRejectedValueOnce(Error('offline')).mockResolvedValueOnce({ id: 'first' });
	await expect(session.addQuestion(undefined, false, 'first')).rejects.toThrow('offline');
	expect(session.promotable).toEqual(['first', 'second']);
	await session.addQuestion(undefined, false, 'first');
	expect(session.promotable).toEqual(['second']);
});
