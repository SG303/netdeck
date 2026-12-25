import { describe, expect, it } from 'vitest';
import {
	addWorkingDays,
	changedAt,
	changedLines,
	checkboxEdit,
	copyText,
	dayLabel,
	dueLabel,
	hasCheckbox,
	quickDates,
	stampTime
} from './format';
import { linkMarkdown } from './model';

describe('linkMarkdown', () => {
	it('links an entry by its id', () => {
		expect(linkMarkdown({ id: 'abc', title: 'Core-Wechsel Nord' })).toBe('[Core-Wechsel Nord](desk:abc)');
	});
	it('escapes brackets and backslashes in titles', () => {
		expect(linkMarkdown({ id: 'abc', title: 'Rack [A]\\B' })).toBe('[Rack \\[A\\]\\\\B](desk:abc)');
	});
});

describe('stampTime', () => {
	const stamped = (line: string) => {
		const change = stampTime(line, '14:17');
		return change && line.slice(0, change.from) + change.insert + line.slice(change.to);
	};
	it.each([
		['', '14:17 '],
		['Anruf', '14:17 Anruf'],
		['09:05 Anruf', '14:17 Anruf'],
		['09:05', '14:17 '],
		['- [ ] Modul bestellen ⭐', '- [ ] 14:17 Modul bestellen ⭐'],
		['- [ ] 09:05 Modul bestellen ⭐', '- [ ] 14:17 Modul bestellen ⭐'],
		['  1. [x] Uplink', '  1. [x] 14:17 Uplink'],
		['- [ ] ', '- [ ] 14:17 '],
		['- [ ]', '- [ ] 14:17 '],
		['- Rack', '- 14:17 Rack'],
		['*wichtig*', '14:17 *wichtig*']
	])('%j becomes %j', (line, expected) => expect(stamped(line)).toBe(expected));
	it('leaves a reference to a task note alone', () => {
		expect(stampTime('- [Rack \\[A\\]](desk:0b9f2a1c-1111-4222-8333-444455556666)', '14:17')).toBeNull();
	});
});

describe('changedAt', () => {
	const now = new Date(2026, 11, 19, 15, 0);
	it('shows today, this year and earlier years differently', () => {
		expect(changedAt(new Date(2026, 11, 19, 13, 56).toISOString(), now)).toBe('Heute, 13:56');
		expect(changedAt(new Date(2026, 11, 15, 9, 7).toISOString(), now)).toBe('15.12., 09:07');
		expect(changedAt(new Date(2025, 0, 2, 9, 7).toISOString(), now)).toBe('02.01.2025');
	});
});

describe('working days and task dates', () => {
	it('skips weekends', () => {
		expect(addWorkingDays(new Date(2026, 11, 17), 3)).toBe('2026-12-22'); // Thursday
		expect(addWorkingDays(new Date(2026, 11, 19), 3)).toBe('2026-12-23'); // Saturday
	});
	it('names the date of a task', () => {
		const now = new Date(2026, 11, 19, 8);
		expect(dueLabel('2026-12-19', now)).toBe('Heute');
		expect(dueLabel('2026-12-18', now)).toBe('Seit gestern');
		expect(dueLabel('2026-12-15', now)).toBe('Seit Di 15.12.');
		expect(dueLabel('2026-12-20', now)).toBe('Morgen');
		expect(dueLabel('2026-12-24', now)).toBe('Do 24.12.');
		expect(dayLabel('2027-01-04', now)).toBe('Mo 04.01.2027');
	});
	it('suggests dates in order, each day once', () => {
		const days = (now: Date) => quickDates(now).map((c) => `${c.label} ${c.day}`);
		expect(days(new Date(2026, 11, 17, 23))).toEqual([
			'Morgen 2026-12-18',
			'Nächsten Montag 2026-12-21',
			'In 3 Arbeitstagen 2026-12-22',
			'In 2 Wochen 2026-12-31'
		]);
		// Sunday: tomorrow is the next Monday. Monday: the next one is a week away.
		expect(days(new Date(2026, 11, 20))[0]).toBe('Morgen 2026-12-21');
		expect(days(new Date(2026, 11, 20))).toHaveLength(3);
		expect(days(new Date(2026, 11, 21))).toContain('Nächsten Montag 2026-12-28');
	});
});

describe('copyText', () => {
	it('puts title, customer and ticket, a blank line and the Markdown', () => {
		expect(copyText('Core-Wechsel', 'Beispiel AG', 'CHA-1234', '# A\n- [ ] x\n')).toBe(
			'Core-Wechsel\nBeispiel AG · CHA-1234\n\n# A\n- [ ] x'
		);
		expect(copyText('Uplink prüfen', '', 'CHA-1')).toBe('Uplink prüfen\nCHA-1');
	});
});

describe('changedLines', () => {
	it('finds the lines a change of the stored text touched', () => {
		expect(changedLines('a\nb\nc', 'a\nx\nc')).toEqual({ at: 1, removed: ['b'], added: ['x'] });
		expect(changedLines('a\nb\nc', 'a\nc')).toEqual({ at: 1, removed: ['b'], added: [] });
		expect(changedLines('a\nc', 'a\nb\nb\nc')).toEqual({ at: 1, removed: [], added: ['b', 'b'] });
		expect(changedLines('a\na', 'a')).toEqual({ at: 1, removed: ['a'], added: [] });
		expect(changedLines('a', 'a')).toEqual({ at: 1, removed: [], added: [] });
	});
});

describe('checkboxes', () => {
	const edited = (line: string, add: boolean) => {
		const { from, to, insert } = checkboxEdit(line, add);
		return line.slice(0, from) + insert + line.slice(to);
	};
	it('adds one to any line and keeps indentation and list marker', () => {
		expect(edited('', true)).toBe('- [ ] ');
		expect(edited('Text', true)).toBe('- [ ] Text');
		expect(edited('\t**Fett**', true)).toBe('\t- [ ] **Fett**');
		expect(edited('-', true)).toBe('- [ ] ');
		expect(edited('  * Text', true)).toBe('  * [ ] Text');
		expect(edited('2. Text', true)).toBe('2. [ ] Text');
		expect(edited('- [x](https://example.com)', true)).toBe('- [ ] [x](https://example.com)');
	});
	it('removes it and keeps the list item', () => {
		expect(edited('- [ ] Text', false)).toBe('- Text');
		expect(edited('  1) [x] Text', false)).toBe('  1) Text');
	});
	it('recognises checkboxes only behind a list marker', () => {
		expect(hasCheckbox('  - [x] Text')).toBe(true);
		expect(hasCheckbox('- [ ]')).toBe(true);
		for (const line of ['', 'Text', '- Text', '[ ] Text', '- [x](https://example.com)']) {
			expect(hasCheckbox(line)).toBe(false);
		}
	});
});
