<script lang="ts">
	// One task: checkbox and star act in place, the text opens the note at its line,
	// a right click or ⋯ opens the menu (decisions 9, 11a and 26b).
	import { tr } from '#lib/i18n/index.svelte.ts';
	import Icon from '#lib/components/Icon.svelte';
	import type { Item } from './board';
	import { entryTitle, isGeneral, rowKey, sameTask } from './board';
	import { dueLabel } from './format';

	let {
		item,
		context = false,
		compact = false,
		linkedProject = '',
		nested = false,
		active = null,
		editing = null,
		onrename,
		oncancel,
		ontoggle,
		onstar,
		onopen,
		onmenu
	}: {
		item: Item;
		context?: boolean;
		compact?: boolean;
		linkedProject?: string;
		nested?: boolean;
		/** The task whose menu is open. */
		active?: Item | null;
		/** The task whose text is being edited. */
		editing?: Item | null;
		onrename: (item: Item, text: string) => void;
		oncancel: () => void;
		ontoggle: (item: Item) => void;
		onstar: (item: Item) => void;
		onopen: (item: Item) => void;
		onmenu: (item: Item, x: number, y: number) => void;
	} = $props();

	const task = $derived(item.task);
	const edited = $derived(editing && sameTask(item, editing) ? editing : null);

	/** Enter and leaving the field save, Esc drops the edit. */
	function field(input: HTMLInputElement) {
		const target = edited!;
		let open = true;
		const finish = (save: boolean) => {
			if (!open) return;
			open = false;
			if (save) onrename(target, input.value);
			else oncancel();
		};
		input.value = target.text;
		input.focus();
		input.select();
		input.onkeydown = (event) => {
			if (event.key === 'Enter' && !event.isComposing) finish(true);
			if (event.key === 'Escape') finish(false);
			event.stopPropagation();
		};
		input.onblur = () => finish(true);
		return () => (open = false);
	}
	const own = $derived(task !== null && task === item.host);
	const where = $derived(
		[
			(task ?? item.host).customer || item.host.customer,
			own ? item.host.ticket || tr.desk.taskNote : entryTitle(item.host),
			!own && !isGeneral(item.row.phase) ? item.row.phase : ''
		]
			.filter(Boolean)
			.join(' · ')
	);
</script>

<!-- The ⋯ button opens the same menu for keyboard and touch. -->
<!-- svelte-ignore a11y_no_static_element_interactions -->
<div
	class="task"
	class:done={item.done}
	class:nested
	class:active={active === item}
	oncontextmenu={(event) => {
		if (edited) return; // the field keeps the browser's own menu
		event.preventDefault();
		onmenu(item, event.clientX, event.clientY);
	}}
>
	<input
		type="checkbox"
		class="tick"
		checked={item.done}
		aria-label={tr.desk.done(item.text)}
		onchange={(e) => {
			e.currentTarget.checked = item.done;
			ontoggle(item);
		}}
	/>
	{#if edited}
		<input type="text" class="input text" maxlength={task ? 300 : 2000} aria-label={tr.desk.editText} {@attach field} />
	{:else}
		<button type="button" class="text" data-key={rowKey(item)} title={tr.desk.openInTheNote} onclick={() => onopen(item)}>{item.text}</button>
	{/if}
	<span class="meta">
		{#if task && !compact}<span class="badge"><Icon name="check" />{tr.desk.taskNote}</span>{/if}
		{#if linkedProject}<span class="badge"><Icon name="folder" />{linkedProject}</span>{/if}
		{#if context && where}<span class="where">{where}</span>{/if}
	</span>
	{#if !item.done}
		{#if item.row.date}
			<span class="badge when" class:due={item.row.group === 'due'}><Icon name="clock" />{dueLabel(item.row.date)}</span>
		{:else if task?.status === 'waiting'}
			<span class="badge when"><Icon name="clock" />{tr.desk.waiting}</span>
		{:else if item.row.group === 'stale'}
			<span class="badge when" title={tr.desk.unchangedForDays(item.row.days)}>{tr.desk.days(item.row.days)}</span>
		{/if}
	{/if}
	<button
		type="button"
		class="star"
		class:on={item.starred}
		aria-pressed={item.starred}
		aria-label={tr.desk.focus2(item.text)}
		title={item.starred ? tr.desk.removeFromFocus : tr.desk.addToFocus}
		onclick={() => onstar(item)}>{item.starred ? '★' : '☆'}</button
	>
	<button
		type="button"
		class="btn sq dots"
		title={tr.desk.moreActionsRightClick}
		aria-label={tr.desk.moreActions(item.text)}
		aria-haspopup="menu"
		aria-expanded={active === item}
		onclick={(event) => {
			const box = event.currentTarget.getBoundingClientRect();
			onmenu(item, box.right - 264, box.bottom + 4);
		}}><Icon name="more" /></button
	>
</div>

<style>
	.task {
		display: flex;
		align-items: center;
		gap: 12px;
		min-height: 38px;
		padding: 4px 6px;
		border-bottom: 1px solid var(--line);
	}
	.task:hover,
	.task.active {
		background: var(--hover);
	}
	.task.nested {
		padding-left: 34px;
	}
	.text {
		flex: 1;
		min-width: 0;
		text-align: left;
		font-size: 13.5px;
		color: var(--ink);
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	input.text {
		height: 28px;
		margin-left: -7px;
		padding: 0 6px;
		border-color: var(--accent);
	}
	button.text:hover {
		text-decoration: underline;
		text-decoration-color: var(--soft);
		text-underline-offset: 3px;
	}
	.done .text {
		color: var(--soft);
		text-decoration: line-through;
	}
	.badge {
		display: inline-flex;
		align-items: center;
		gap: 5px;
		color: var(--soft);
		font-size: 12px;
		white-space: nowrap;
	}
	.badge.due {
		color: var(--warn);
	}
	.badge :global(.i) {
		width: 13px;
		height: 13px;
	}
	.where {
		color: var(--soft);
		font-size: 12px;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
		max-width: 38%;
	}
	.star {
		width: 24px;
		font-size: 16px;
		line-height: 1;
		color: var(--soft);
	}
	.star.on {
		color: var(--warn);
	}
	.star:hover {
		color: var(--warn);
	}
	.dots {
		flex: none;
		color: var(--soft);
	}
	.meta {
		display: contents;
	}
	/* Narrow dashboard column: details move below the text. */
	@container tasks (max-width: 640px) {
		.task {
			display: grid;
			grid-template-columns: auto minmax(0, 1fr) auto auto auto;
			gap: 0 10px;
		}
		.task > * {
			grid-row: 1 / 3;
		}
		.text {
			grid-area: 1 / 2;
		}
		.meta {
			display: flex;
			flex-wrap: wrap;
			gap: 0 10px;
			grid-area: 2 / 2;
			min-width: 0;
		}
		.when {
			grid-column: 3;
		}
		.star {
			grid-column: 4;
		}
		.dots {
			grid-column: 5;
		}
		.where {
			max-width: 100%;
		}
	}
	/* At the minimum width the date moves down too, so the text stays readable. */
	@container tasks (max-width: 460px) {
		.task > * {
			grid-row: 1 / 4;
		}
		.text {
			grid-row: 1;
			white-space: normal;
			overflow-wrap: anywhere;
		}
		.meta {
			grid-row: 2;
		}
		.when {
			grid-area: 3 / 2;
		}
	}
</style>
