<script lang="ts">
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { page } from '$app/state';
	import { api } from '#lib/api.ts';
	import PageHeader from '#lib/components/PageHeader.svelte';
	import Icon from '#lib/components/Icon.svelte';
	import { setTitle } from '#lib/title.svelte.ts';
	import { base, errorText, states, type Summary } from './model';
	import Workspace from './Workspace.svelte';
	import './mac.css';

	const mode = $derived.by(() => {
		const value = page.url.searchParams.get('plan') ?? 'quick';
		return /^(quick|list|new|[1-9][0-9]*)$/.test(value) ? value : 'list';
	});
	let list = $state<Summary[]>([]);
	let error = $state('');
	$effect(() => {
		setTitle(() => `${tr.mac.macComparison} – netdeck`);
		if (mode === 'list') {
			void api.get<Summary[]>(base + '/plans').then(items => list = items)
				.catch((e: unknown) => error = errorText(e));
		}
	});
</script>

<PageHeader>
	{#snippet crumbs()}<b>{tr.mac.macComparison}</b>{/snippet}
	{#snippet actions()}
		{#if mode === 'list'}<a class="btn pri" href="/m/mac?plan=new"><Icon name="plus" />{tr.mac.newMigration}</a>{/if}
	{/snippet}
</PageHeader>
<div class="tbar">
	<a class="vt" class:on={mode === 'quick'} href="/m/mac">{tr.mac.quickComparison}</a>
	<a class="vt" class:on={mode !== 'quick'} href="/m/mac?plan=list">{tr.mac.migrations}</a>
</div>
<div class="page mac">
	{#key mode}
		{#if mode === 'list'}
			<div class="wrap">
				<h1>{tr.mac.migrations}</h1>
				<p class="s">{tr.mac.switchesCapturedBeforeAndAfter}</p>
				{#if error}<p class="down">{error}</p>{/if}
				{#each Object.entries(states) as [key, label] (key)}
					{@const group = list.filter(p => p.status === key)}
					{#if group.length}
						<section class="blk">
							<h2>{label} · {group.length}</h2>
							<div class="rows">
								{#each group as item (item.id)}
									<a class="lrow" href="/m/mac?plan={item.id}">
										<span class="ss {key === 'active' ? 'run' : key === 'closed' ? 'done' : 'prep'}"></span>
										<b>{item.name}</b><span class="s">{item.customer}</span>
										<span class="s">{item.day}</span><Icon name="chevron-right" />
									</a>
								{/each}
							</div>
						</section>
					{/if}
				{/each}
				{#if !list.length && !error}
					<div class="empty">{tr.mac.noMigrationsYet} <a href="/m/mac?plan=new">{tr.mac.createTheFirstMigration}</a></div>
				{/if}
			</div>
		{:else}
			<Workspace {mode} />
		{/if}
	{/key}
</div>

<style>
	.lrow { grid-template-columns: auto 1fr 1fr auto auto; overflow-wrap: anywhere; }
	.empty a { color: var(--accent); }
</style>
