<script lang="ts">
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { onMount } from 'svelte';
	import { ago, clock, dayTime, plural } from '#lib/format.ts';
	import Icon from '#lib/components/Icon.svelte';
	import PageHeader from '#lib/components/PageHeader.svelte';
	import { loadSummary, ping } from '#lib/ping.svelte.ts';
	import { setTitle } from '#lib/title.svelte.ts';
	import type { SessionSummary } from '#lib/types.ts';

	type View = 'open' | 'closed' | 'all';
	let view = $state<View>('all');
	let query = $state('');
	let searching = $state(false);
	let collapsed = $state<Record<string, boolean>>({});

	onMount(() => {
		setTitle(() => tr.ping.pingMonitorNetdeck);
		void loadSummary();
	});

	const summary = $derived(ping.summary);
	const visible = $derived(
		(summary?.sessions ?? []).filter((s) => {
			if (view === 'open' && s.status === 'closed') return false;
			if (view === 'closed' && s.status !== 'closed') return false;
			const q = query.trim().toLowerCase();
			return !q || `${s.name} ${s.customer}`.toLowerCase().includes(q);
		})
	);
	const groups = $derived(
		[
			{ id: 'running', label: tr.ping.running, glyph: 'run' },
			{ id: 'prep', label: tr.common.preparation, glyph: 'prep' },
			{ id: 'closed', label: tr.common.closed, glyph: 'done' }
		].map((g) => ({ ...g, sessions: visible.filter((s) => s.status === g.id) }))
	);
	const usage = $derived(summary ? summary.active_targets / summary.max_active_targets : 0);

	function baseline(s: SessionSummary) {
		if (!s.baseline_at) return '';
		return s.status === 'closed' ? dayTime(s.baseline_at).replace(/^heute /, '') : clock(s.baseline_at);
	}
</script>

<PageHeader>
	{#snippet crumbs()}<b>{tr.ping.pingMonitor}</b>{/snippet}
	{#snippet actions()}
		<a class="btn pri" href="/m/ping/new"><Icon name="plus" />{tr.ping.newSession}</a>
	{/snippet}
</PageHeader>

<div class="tbar">
	<button type="button" class="vt" class:on={view === 'open'} onclick={() => (view = 'open')}>{tr.common.open}</button>
	<button type="button" class="vt" class:on={view === 'closed'} onclick={() => (view = 'closed')}>{tr.common.closed}</button>
	<button type="button" class="vt" class:on={view === 'all'} onclick={() => (view = 'all')}>{tr.common.all}</button>
	<div class="spacer"></div>
	{#if summary}
		<span class="cap">
			{tr.ping.ofTargetsActive(summary.active_targets, summary.max_active_targets)}
			<span class="meter" role="img" aria-label={tr.ping.percent(Math.round(usage * 100))}>
				<i style:width="{Math.min(100, usage * 100)}%"></i>
			</span>
		</span>
	{/if}
	{#if searching}
		<!-- svelte-ignore a11y_autofocus -->
		<input class="input search" bind:value={query} placeholder={tr.ping.searchSessions} aria-label={tr.ping.searchSessions} autofocus />
	{:else}
		<button type="button" class="btn" onclick={() => (searching = true)}><Icon name="search" />{tr.ping.search}</button>
	{/if}
</div>

<div class="colh">
	<span></span><span>{tr.ping.session}</span><span class="tr">{tr.ping.targets}</span><span class="tr">{tr.ping.missingColumn}</span>
	<span class="tr">{tr.ping.back2}</span><span class="tr">{tr.ping.notBefore}</span><span>{tr.ping.baseline}</span>
	<span class="tr">{tr.ping.lastMeasurement}</span>
</div>
<div class="list">
	{#each groups as g (g.id)}
		{#if g.sessions.length}
			<button type="button" class="grp" onclick={() => (collapsed[g.id] = !collapsed[g.id])} aria-expanded={!collapsed[g.id]}>
				<Icon name={collapsed[g.id] ? 'chevron-right' : 'chevron-down'} />
				<span class="ss {g.glyph}"></span>{g.label}<span class="c">{g.sessions.length}</span>
			</button>
			{#if !collapsed[g.id]}
				{#each g.sessions as s (s.id)}
					<a class="srow" href="/m/ping/{s.id}">
						<span class="ss {g.glyph}"></span>
						<span class="name"><span class="n">{s.name}</span> <span class="q">{s.customer}</span></span>
						<span class="tr s">{s.counts.targets}</span>
						{#if s.baseline_at}
							<span class="tr strong" class:down={s.counts.missing > 0} class:q={s.counts.missing === 0}>{s.counts.missing}</span>
							<span class="tr s">{s.counts.back}</span>
							<span class="tr q">{s.counts.before}</span>
							<span class="s">{baseline(s)}</span>
						{:else}
							<span class="tr q">–</span><span class="tr q">–</span><span class="tr q">–</span>
							<span class="warnc">{tr.ping.missing}</span>
						{/if}
						<!-- The same numbers for a narrow window, where the columns do not fit. -->
						<span class="counts s">
							{plural(s.counts.targets, tr.common.target, tr.common.targets)}{#if s.baseline_at},
								<b class:down={s.counts.missing > 0}>{tr.common.missing(s.counts.missing)}</b>{tr.ping.backNotBefore(s.counts.back, s.counts.before)}{:else},
								<span class="warnc">{tr.common.baselineMissing}</span>{/if}
						</span>
						<span class="tr q">
							{s.status === 'closed' ? dayTime(s.closed_at).replace(/^heute /, '') : ago(s.last_measurement)}
						</span>
					</a>
				{/each}
			{/if}
		{/if}
	{/each}
	{#if summary && visible.length === 0 && summary.sessions.length > 0}
		<div class="empty">{tr.ping.noSessionMatchesTheSelection}</div>
	{:else if summary && summary.sessions.length === 0}
		<div class="empty">
			{tr.ping.noSessionsYetCreateOne}
			<div class="cta"><a class="btn pri" href="/m/ping/new"><Icon name="plus" />{tr.ping.newSession}</a></div>
		</div>
	{/if}
</div>

<style>
	.cap {
		display: flex;
		align-items: center;
		gap: 10px;
		color: var(--soft);
		margin-right: 8px;
	}
	.meter {
		width: 90px;
		height: 4px;
		border-radius: 2px;
		background: var(--line-strong);
		overflow: hidden;
	}
	.meter i {
		display: block;
		height: 100%;
		background: var(--soft);
	}
	.search {
		height: 28px;
		width: 200px;
	}
	.list {
		flex: 1;
		overflow: auto;
		min-height: 0;
	}
	.srow,
	.colh {
		display: grid;
		grid-template-columns: 12px minmax(0, 1.6fr) 44px 84px 80px 94px 136px 136px;
		align-items: center;
		gap: 14px;
		padding: 0 20px 0 40px;
		border-bottom: 1px solid var(--line);
	}
	.srow {
		height: 44px;
	}
	.srow:hover {
		background: var(--hover);
	}
	.colh {
		height: 30px;
		color: var(--soft);
		font-size: 12px;
		flex: none;
	}
	.name {
		min-width: 0;
		overflow: hidden;
		white-space: nowrap;
		text-overflow: ellipsis;
	}
	.n {
		font-weight: 500;
	}
	.strong {
		font-weight: 500;
	}
	.grp .ss {
		margin-right: -2px;
	}
	.cta {
		margin-top: 14px;
	}
	/* Half a screen: one line for the session, its counts below. */
	@media (max-width: 1080px) {
		.colh {
			display: none;
		}
		.srow {
			grid-template-columns: 12px minmax(0, 1fr) auto;
			height: auto;
			gap: 2px 14px;
			padding-block: 8px;
		}
		.srow > .name {
			grid-column: 2 / 4;
		}
		.srow > :nth-child(n + 3) {
			grid-row: 2;
			display: none;
		}
		.srow > .counts {
			grid-column: 2;
			display: block;
			text-align: left;
		}
		.srow > :last-child {
			grid-column: 3;
			display: block;
		}
	}
	@media (min-width: 1081px) {
		.counts {
			display: none;
		}
	}
</style>
