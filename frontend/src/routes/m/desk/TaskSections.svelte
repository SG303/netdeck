<script lang="ts">
	// The dashboard overview: what matters today, every task in exactly one section.
	// The server decides the section (board.py, group).
	import Icon from '#lib/components/Icon.svelte';
	import type { Arrangement, Item } from './board';
	import type { Recent } from './dashboard';
	import Fold from './Fold.svelte';
	import { changedAt } from './format';
	import TaskRow from './TaskRow.svelte';

	let {
		view,
		planned,
		done,
		recent,
		...rowProps
	}: {
		view: Arrangement;
		planned: boolean;
		done: boolean;
		/** Recently edited notes, or null while they are hidden. */
		recent: Recent[] | null;
		active: Item | null;
		editing: Item | null;
		onrename: (item: Item, text: string) => void;
		oncancel: () => void;
		ontoggle: (item: Item) => void;
		onstar: (item: Item) => void;
		onopen: (item: Item) => void;
		onmenu: (item: Item, x: number, y: number) => void;
	} = $props();

	/** Old tasks beyond this wait behind a button, so a long list does not bury the rest. */
	const STALE_SHOWN = 10;
	let allStale = $state(false);

	const items = $derived(
		view.items
			.flatMap((item) => [item, ...item.children])
			.filter((item) => item.host.status !== 'closed')
	);
	const of = (group: Item['row']['group']) => items.filter((item) => item.row.group === group);
	const byDate = (a: Item, b: Item) => (a.row.date ?? '9').localeCompare(b.row.date ?? '9');
	const stale = $derived(of('stale').sort((a, b) => b.row.days - a.row.days));
</script>

{#snippet rows(list: Item[], empty: string)}
	{#each list as item (`${item.row.entry}:${item.row.line}:${item.task?.id ?? ''}`)}
		<TaskRow {item} context compact {...rowProps} />
	{:else}
		<p class="empty">{empty}</p>
	{/each}
{/snippet}

<Fold id="Fällig" label="Fällig" count={of('due').length}>
	{@render rows(of('due').sort(byDate), 'Heute ist nichts fällig.')}
</Fold>
<Fold id="Fokus" label="Fokus" count={of('focus').length}>
	{@render rows(of('focus'), 'Mit dem Stern bleibt ein Task immer hier sichtbar.')}
</Fold>
{#if stale.length}
	<Fold id="Liegengeblieben" label="Liegengeblieben" count={stale.length} hint="seit 14 Tagen oder länger offen">
		{@render rows(allStale ? stale : stale.slice(0, STALE_SHOWN), '')}
		{#if stale.length > STALE_SHOWN}
			<button type="button" class="more" onclick={() => (allStale = !allStale)}>
				{allStale ? 'Weniger anzeigen' : `${stale.length - STALE_SHOWN} weitere anzeigen`}
			</button>
		{/if}
	</Fold>
{/if}
<Fold id="Weitere offene" label="Weitere offene" count={of('open').length} closed>
	{@render rows(of('open'), 'Keine weiteren offenen Tasks.')}
</Fold>
{#if planned}
	<Fold id="Geplant" label="Geplant" count={of('planned').length} hint="erscheinen am Stichtag von selbst">
		{@render rows(of('planned').sort(byDate), 'Keine geplanten Tasks.')}
	</Fold>
{/if}
{#if done}
	<Fold id="Erledigt" label="Erledigt" count={of('done').length}>
		{@render rows(of('done'), 'Noch nichts erledigt.')}
	</Fold>
{/if}
{#if recent}
	<Fold id="Zuletzt bearbeitet" label="Zuletzt bearbeitet" count={recent.length}>
		{#each recent as note (note.id)}
			<a class="note" href="/m/desk/note/{note.id}">
				<Icon name="note" /><b>{note.title || 'Ohne Titel'}</b>
				<small>{note.customer}</small><small>{changedAt(note.modified)}</small>
			</a>
		{:else}
			<p class="empty">Noch keine Einträge</p>
		{/each}
	</Fold>
{/if}

<style>
	.empty {
		padding: 0 6px 8px;
		color: var(--soft);
		font-size: 12px;
	}
	.more {
		padding: 8px 6px;
		color: var(--accent);
		font-size: 12.5px;
	}
	.more:hover {
		text-decoration: underline;
	}
	.note {
		display: flex;
		align-items: center;
		gap: 10px;
		min-height: 34px;
		padding: 0 6px;
		border-radius: 6px;
	}
	.note:hover {
		background: var(--hover);
	}
	.note b {
		flex: 1;
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		font-weight: 450;
	}
	.note small,
	.note :global(.i) {
		color: var(--soft);
		font-size: 12px;
		white-space: nowrap;
	}
</style>
