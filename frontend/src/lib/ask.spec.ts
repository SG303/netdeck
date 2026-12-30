import { expect, it } from 'vitest';
import { ask, asked, reply } from './ask.svelte';

it('answers once and closes', async () => {
	const answer = ask({ title: 'Löschen?', action: 'Löschen' });
	expect(asked.question?.title).toBe('Löschen?');
	reply(true);
	reply(false); // the dialog closes as well: no second answer
	expect(await answer).toBe(true);
	expect(asked.question).toBeNull();
});

it('takes a new question as a no to the one before', async () => {
	const first = ask({ title: 'Eins?', action: 'Ja' });
	const second = ask({ title: 'Zwei?', action: 'Ja' });
	expect(await first).toBe(false);
	expect(asked.question?.title).toBe('Zwei?');
	reply(true);
	expect(await second).toBe(true);
});
