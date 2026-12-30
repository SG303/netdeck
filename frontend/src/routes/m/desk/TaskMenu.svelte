<script lang="ts">
	// Everything a task can do, at the pointer (right click) or under its ⋯ button.
	import { locale, tr } from '#lib/i18n/index.svelte.ts';
	import { onMount, tick } from 'svelte';
	import Icon from '#lib/components/Icon.svelte';
	import type { Item, Target } from './board';
	import { dayLabel, isoDay, quickDates } from './format';

	let {
		item,
		x,
		y,
		onclose,
		ontoggle,
		onstar,
		ondate,
		oncopy,
		onopen,
		onpromote,
		targets,
		onedit,
		onmove,
		onremove
	}: {
		item: Item;
		x: number;
		y: number;
		onclose: () => void;
		ontoggle: (item: Item) => void;
		onstar: (item: Item) => void;
		ondate: (item: Item, day: string | null) => void;
		oncopy: (item: Item) => void;
		onopen: (item: Item) => void;
		onpromote: (item: Item) => void;
		targets: () => Target[];
		onedit: (item: Item) => void;
		onmove: (item: Item, target: Target) => void;
		onremove: (item: Item) => void;
	} = $props();

	let root = $state<HTMLDivElement>();
	/** First day of the month in the calendar; undefined shows the menu. */
	let month = $state.raw<Date>();
	/** The page of the menu that replaces the list of actions, besides the calendar. */
	let step = $state<'' | 'move' | 'delete'>('');
	let search = $state('');
	const choices = $derived.by(() => {
		if (step !== 'move') return [];
		const words = search.toLowerCase().split(/\s+/);
		return targets().filter((t) => words.every((w) => `${t.title} ${t.customer}`.toLowerCase().includes(w)));
	});
	const now = new Date();
	const today = isoDay(now);

	const days = $derived.by(() => {
		if (!month) return [];
		const count = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate();
		return Array.from({ length: count }, (_, n) => isoDay(new Date(month!.getFullYear(), month!.getMonth(), n + 1)));
	});

	/** Keeps the whole menu inside the window. */
	async function place() {
		await tick();
		if (!root) return;
		const { clientWidth, clientHeight } = document.documentElement;
		root.style.left = `${Math.max(8, Math.min(x, clientWidth - root.offsetWidth - 8))}px`;
		root.style.top = `${Math.max(8, Math.min(y, clientHeight - root.offsetHeight - 8))}px`;
	}

	async function show(next: Date | undefined, page: typeof step = '') {
		month = next;
		step = page;
		await place();
		// A month button that was just pressed keeps the focus.
		if (!root?.contains(document.activeElement)) {
			(root?.querySelector<HTMLElement>('.find, .chosen, .days button:not(:disabled)') ?? root)?.focus();
		}
	}
	const calendar = () => {
		const start = item.row.date && item.row.date > today ? new Date(`${item.row.date}T12:00`) : now;
		return show(new Date(start.getFullYear(), start.getMonth(), 1));
	};
	const turn = (step: number) => show(new Date(month!.getFullYear(), month!.getMonth() + step, 1));

	function run(action: () => void) {
		// The action reads the item, which is gone once the menu is closed.
		action();
		onclose();
	}

	function onkeydown(event: KeyboardEvent) {
		const steps: Record<string, number> = month
			? { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }
			: { ArrowUp: -1, ArrowDown: 1 };
		const by = steps[event.key];
		if (event.key === 'Tab') onclose();
		if (!by || !root) return;
		event.preventDefault();
		event.stopPropagation();
		const all = [...root.querySelectorAll<HTMLElement>(month ? '.days button:not(:disabled)' : '.it')];
		const at = all.indexOf(document.activeElement as HTMLElement);
		if (month) all[at < 0 ? 0 : Math.max(0, Math.min(all.length - 1, at + by))]?.focus();
		else all[at < 0 ? (by > 0 ? 0 : all.length - 1) : (at + by + all.length) % all.length]?.focus();
	}

	onMount(() => {
		const opener = document.activeElement as HTMLElement | null;
		void place().then(() => root?.focus({ preventScroll: true }));
		const outside = (event: Event) => {
			if (!root?.contains(event.target as Node)) onclose();
		};
		const escape = (event: KeyboardEvent) => {
			if (event.key !== 'Escape') return;
			event.stopPropagation();
			onclose();
			opener?.focus({ preventScroll: true });
		};
		document.addEventListener('pointerdown', outside);
		document.addEventListener('wheel', outside, { passive: true });
		document.addEventListener('keydown', escape, true);
		window.addEventListener('resize', onclose);
		return () => {
			document.removeEventListener('pointerdown', outside);
			document.removeEventListener('wheel', outside);
			document.removeEventListener('keydown', escape, true);
			window.removeEventListener('resize', onclose);
		};
	});
</script>

{#snippet entry(icon: string, label: string, action: () => void, note = '', danger = false)}
	<button type="button" role="menuitem" class="it" class:danger onclick={() => run(action)}>
		<Icon name={icon} /><span class="name">{label}</span>{#if note}<small>{note}</small>{/if}
	</button>
{/snippet}

{#snippet back(label: string)}
	<button type="button" class="it" onclick={() => void show(undefined)}><Icon name="chevron-left" />{label}</button>
{/snippet}

<div
	class="pop"
	role="menu"
	tabindex="-1"
	aria-label={tr.desk.actions(item.text)}
	bind:this={root}
	{onkeydown}
	oncontextmenu={(event) => event.preventDefault()}
>
	{#if month}
		{@render back(tr.common.back)}
		<hr />
		<div class="month">
			<b>{month.toLocaleDateString(locale(), { month: 'long', year: 'numeric' })}</b>
			<button type="button" class="btn sq" aria-label={tr.desk.previousMonth} disabled={isoDay(month) <= today} onclick={() => void turn(-1)}
				><Icon name="chevron-left" /></button
			>
			<button type="button" class="btn sq" aria-label={tr.desk.nextMonth} onclick={() => void turn(1)}><Icon name="chevron-right" /></button>
		</div>
		<div class="days">
			{#each [1, 2, 3, 4, 5, 6, 0] as weekday (weekday)}<span>{tr.common.weekdays[weekday]}</span>{/each}
			{#each days as day, index (day)}
				<button
					type="button"
					class:today={day === today}
					class:chosen={day === item.row.date}
					style:grid-column={index ? undefined : ((month.getDay() + 6) % 7) + 1}
					disabled={day < today}
					aria-label={dayLabel(day)}
					onclick={() => run(() => ondate(item, day))}>{index + 1}</button
				>
			{/each}
		</div>
	{:else if step === 'move'}
		{@render back(tr.common.back)}
		<hr />
		<input
			class="input find"
			placeholder={tr.desk.searchForANoteOr}
			aria-label={tr.desk.searchForANoteOr}
			bind:value={search}
			onkeydown={(event) => {
				if (event.key === 'Enter' && choices[0]) run(() => onmove(item, choices[0]));
			}}
		/>
		<div class="targets">
			{#each choices as target (target.id)}
				{@render entry(target.project ? 'folder' : 'note', target.title, () => onmove(item, target), target.customer)}
			{:else}
				<div class="label">{tr.desk.noNoteFound}</div>
			{/each}
		</div>
	{:else if step === 'delete'}
		<p class="ask">{tr.desk.deleteTheTaskNoteWith}</p>
		{@render back(tr.common.cancel)}
		{@render entry('trash', tr.desk.deleteTaskNote, () => onremove(item), '', true)}
	{:else}
		{@render entry('check', item.done ? tr.common.reopen : tr.common.done, () => ontoggle(item))}
		{@render entry('star', item.starred ? tr.desk.removeFromFocus : tr.desk.addToFocus, () => onstar(item))}
		{#if !item.done}
			<hr />
			<div class="label">{tr.desk.showAgain}</div>
			{#each quickDates(now) as choice (choice.day)}
				{@render entry('clock', choice.label, () => ondate(item, choice.day), dayLabel(choice.day))}
			{/each}
			<button type="button" role="menuitem" class="it" onclick={() => void calendar()}><Icon name="calendar" />{tr.desk.chooseADate}</button>
			{#if item.row.date}
				{@render entry('x', tr.desk.removeDate, () => ondate(item, null), dayLabel(item.row.date))}
			{/if}
		{/if}
		<hr />
		{@render entry('edit', tr.desk.editText, () => onedit(item))}
		{#if item.row.kind === 'line'}
			<button type="button" role="menuitem" class="it" onclick={() => void show(undefined, 'move')}><Icon name="move" />{tr.desk.moveTo}</button>
		{/if}
		{@render entry('copy', tr.common.copy, () => oncopy(item))}
		{@render entry('external', tr.desk.openInTheNote, () => onopen(item))}
		{#if item.row.kind === 'line'}
			{@render entry('promote', tr.desk.turnIntoATaskNote, () => onpromote(item))}
		{/if}
		<hr />
		{#if item.row.kind === 'line'}
			{@render entry('trash', tr.common.delete, () => onremove(item), '', true)}
		{:else}
			<button type="button" role="menuitem" class="it danger" onclick={() => void show(undefined, 'delete')}><Icon name="trash" />{tr.desk.deleteTaskNote2}</button>
		{/if}
	{/if}
</div>

<style>
	.pop {
		position: fixed;
		z-index: 30;
		width: 264px;
		max-height: calc(100vh - 16px);
		overflow: auto;
		padding: 4px;
		background: var(--surface-2);
		border: 1px solid var(--line-strong);
		border-radius: 8px;
		box-shadow: var(--shadow);
	}
	.pop:focus {
		outline: none;
	}
	.it {
		display: flex;
		align-items: center;
		gap: 9px;
		width: 100%;
		min-height: 29px;
		padding: 0 8px;
		border-radius: 5px;
		text-align: left;
		white-space: nowrap;
	}
	.it:hover,
	.it:focus-visible,
	.days button:hover:not(:disabled) {
		background: color-mix(in srgb, var(--accent) 14%, transparent);
	}
	.it:focus-visible {
		outline: none;
	}
	.it :global(.i) {
		color: var(--soft);
	}
	.it small {
		margin-left: auto;
		color: var(--soft);
		font-size: 12px;
	}
	.name {
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.danger,
	.danger :global(.i) {
		color: var(--critical);
	}
	.find {
		width: 100%;
		height: 30px;
		margin: 2px 0 4px;
	}
	.targets {
		height: 238px;
		overflow: auto;
	}
	.ask {
		padding: 6px 8px;
		color: var(--soft);
	}
	hr {
		border: 0;
		border-top: 1px solid var(--line);
		margin: 4px -4px;
	}
	.label {
		padding: 5px 8px 3px;
		color: var(--soft);
		font-size: 12px;
	}
	.month {
		display: flex;
		align-items: center;
		padding: 2px 2px 4px 8px;
	}
	.month b {
		margin-right: auto;
		font-weight: 600;
	}
	.days {
		display: grid;
		grid-template-columns: repeat(7, 1fr);
		gap: 1px;
		padding: 0 2px 4px;
	}
	.days > * {
		display: grid;
		place-items: center;
		height: 30px;
		border-radius: 6px;
		font-size: 12.5px;
	}
	.days span {
		height: 22px;
		color: var(--soft);
		font-size: 11.5px;
	}
	.days button:disabled {
		color: var(--soft);
		opacity: 0.5;
		cursor: default;
	}
	.days .today {
		box-shadow: inset 0 0 0 1px var(--line-strong);
	}
	.days .chosen {
		background: var(--accent);
		color: var(--accent-on);
	}
</style>
