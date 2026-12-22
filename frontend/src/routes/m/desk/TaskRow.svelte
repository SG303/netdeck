<script lang="ts">
	// One task in the Tasks view: checkbox and star act in place, the text opens
	// the note at its line (decisions 9, 11a and 26b).
	import Menu from '#lib/components/Menu.svelte';
	import Icon from '#lib/components/Icon.svelte';
	import type { Item } from './board';
	import { entryTitle } from './board';
	import { followUpLabel, isDue } from './format';

	let {
		item,
		context = false,
		compact = false,
		linkedProject = '',
		nested = false,
		ontoggle,
		onstar,
		onopen,
		onpromote,
		oncopy
	}: {
		item: Item;
		context?: boolean;
		compact?: boolean;
		linkedProject?: string;
		nested?: boolean;
		ontoggle: (item: Item) => void;
		onstar: (item: Item) => void;
		onopen: (item: Item) => void;
		onpromote: (item: Item) => void;
		oncopy: (item: Item) => void;
	} = $props();

	const task = $derived(item.task);
	const due = $derived(task?.status === 'waiting' && isDue(task.follow_up));
	const where = $derived(
		[
			item.host.customer,
			item.host.kind === 'task' ? item.host.ticket : entryTitle(item.host),
			item.row.kind === 'line' && item.row.phase !== 'Allgemein' ? item.row.phase : ''
		]
			.filter(Boolean)
			.join(' · ')
	);
</script>

<div class="task" class:done={item.done} class:nested>
	<input
		type="checkbox"
		class="tick"
		checked={item.done}
		aria-label="Erledigt: {item.text}"
		onchange={(e) => {
			e.currentTarget.checked = item.done;
			ontoggle(item);
		}}
	/>
	<button type="button" class="text" title="In der Notiz öffnen" onclick={() => onopen(item)}>{item.text}</button>
	<span class="meta">
		{#if task?.status === 'waiting'}
			<span class="badge" class:due>
				<Icon name="clock" />Nachfassen{task.follow_up ? ` ${followUpLabel(task.follow_up).toLowerCase()}` : ''}
			</span>
		{/if}
		{#if task && !compact}<span class="badge kind"><Icon name="check" />Task-Notiz</span>{/if}
		{#if linkedProject}<span class="badge"><Icon name="folder" />{linkedProject}</span>{/if}
		{#if context && where}<span class="where">{where}</span>{/if}
	</span>
	{#if !compact}
		<span class="tools">
			{#if item.row.kind === 'line'}
				<button
					type="button"
					class="btn sq"
					title="Als Task-Notiz anlegen (z. B. um nachzufassen)"
					aria-label="Als Task-Notiz anlegen: {item.text}"
					onclick={() => onpromote(item)}><Icon name="promote" /></button
				>
			{/if}
			<button
				type="button"
				class="btn sq"
				title="Kopieren"
				aria-label="Kopieren: {item.text}"
				onclick={() => oncopy(item)}><Icon name="copy" /></button
			>
		</span>
	{/if}
	<button
		type="button"
		class="star"
		class:on={item.starred}
		aria-pressed={item.starred}
		aria-label="Fokus: {item.text}"
		title={item.starred ? 'Aus dem Fokus nehmen' : 'In den Fokus'}
		onclick={() => onstar(item)}>{item.starred ? '★' : '☆'}</button
	>
	{#if compact}
		<Menu
			title={`Weitere Aktionen: ${item.text}`}
			items={[
				{ label: 'Kopieren', icon: 'copy', action: () => oncopy(item) },
				...(item.row.kind === 'line'
					? [{ label: 'Als Task-Notiz anlegen', icon: 'promote', action: () => onpromote(item) }]
					: [])
			]}
		/>
	{/if}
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
	.task:hover {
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
		color: var(--t1);
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.text:hover {
		text-decoration: underline;
		text-decoration-color: var(--t3);
		text-underline-offset: 3px;
	}
	.done .text {
		color: var(--t3);
		text-decoration: line-through;
	}
	.badge {
		display: inline-flex;
		align-items: center;
		gap: 5px;
		color: var(--t2);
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
		color: var(--t3);
		font-size: 12px;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
		max-width: 38%;
	}
	.tools {
		display: inline-flex;
		opacity: 0;
	}
	.task:hover .tools,
	.task:focus-within .tools {
		opacity: 1;
	}
	.star {
		width: 24px;
		font-size: 16px;
		line-height: 1;
		color: var(--t3);
	}
	.star.on {
		color: var(--warn);
	}
	.star:hover {
		color: var(--warn);
	}
	.meta {
		display: contents;
	}
	/* Narrow dashboard column: details move below the text. */
	@container tasks (max-width: 560px) {
		.task {
			display: grid;
			grid-template-columns: auto minmax(0, 1fr) auto auto;
			gap: 0 10px;
		}
		.meta {
			display: flex;
			flex-wrap: wrap;
			gap: 0 10px;
			grid-area: 2 / 2;
			min-width: 0;
		}
		.where {
			max-width: 100%;
		}
	}
</style>
