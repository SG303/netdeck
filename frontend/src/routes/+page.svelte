<script lang="ts">
	import { onMount } from 'svelte';
	import { api } from '#lib/api.ts';
	import { clock, dayTime, plural } from '#lib/format.ts';
	import { subscribe } from '#lib/events.svelte.ts';
	import Icon from '#lib/components/Icon.svelte';
	import PageHeader from '#lib/components/PageHeader.svelte';
	import { openSessions } from '#lib/ping.svelte.ts';
	import { setTitle } from '#lib/title.svelte.ts';
	import type { ModuleInfo, SystemInfo } from '#lib/types.ts';

	import { watchDashboard, type Counts } from './m/desk/dashboard';

	let desk = $state<Counts>();
	watchDashboard<Counts>(true, (counts) => (desk = counts));

	let modules = $state<ModuleInfo[]>([]);
	let system = $state<SystemInfo | null>(null);
	const sessions = $derived(openSessions());

	const unsaved = $derived(
		system?.backup.failed
			? 'Die letzte Sicherung ist fehlgeschlagen.'
			: system?.backup.second?.message
				? 'Die Kopie an den zweiten Sicherungsort ist fehlgeschlagen.'
				: ''
	);

	async function loadSystem() {
		system = await api.get<SystemInfo>('/api/system');
	}

	onMount(() => {
		setTitle('netdeck');
		void loadSystem();
		void api.get<ModuleInfo[]>('/api/modules').then((list) => (modules = list));
		return subscribe(['core.backups'], () => void loadSystem());
	});
</script>

<PageHeader>
	{#snippet crumbs()}<b>Start</b>{/snippet}
</PageHeader>

<div class="page">
	<div class="wrap">
		{#if unsaved}
			<p class="unsaved" role="status"><Icon name="alert" /><span>{unsaved} <a href="/settings#backups">Einstellungen öffnen</a></span></p>
		{/if}
		<section class="blk first">
			<h2>Offene Sitzungen</h2>
			<div class="rows">
				{#each sessions as s (s.id)}
					<a class="lrow run" href="/m/ping/{s.id}">
						<span class="ss" class:run={s.status === 'running'} class:prep={s.status === 'prep'}></span>
						<span class="title"><span class="n">{s.name}</span> <span class="q">{s.customer}</span></span>
						{#if s.status === 'prep'}
							<span class="warnc strong">Ausgangslage fehlt</span>
							<span class="tr q">{plural(s.counts.targets, 'Ziel', 'Ziele')}</span>
						{:else if s.counts.missing > 0}
							<span class="down strong"><span class="p down lead"></span>{s.counts.missing} fehlen noch</span>
							<span class="tr q">seit {clock(s.baseline_at)}</span>
						{:else}
							<span class="okc strong"><span class="p up lead"></span>alle da</span>
							<span class="tr q">seit {clock(s.baseline_at)}</span>
						{/if}
					</a>
				{:else}
					<div class="none">
						Keine offenen Sitzungen. <a href="/m/ping/new">Neue Ping-Sitzung anlegen</a>
					</div>
				{/each}
			</div>
		</section>

		{#if desk}
			<section class="blk">
				<h2>Desk</h2>
				<div class="rows">
					<a class="lrow desk" href="/m/desk">
						<span>{desk.pending} offene Tasks</span>
						<span>{desk.focus} im Fokus</span>
						<span class:warnc={desk.due > 0}>{desk.due} fällig</span>
						<span class="tr"><span class="kbd">Alt+Q</span> Tagesnotiz</span>
					</a>
				</div>
			</section>
		{/if}

		<section class="blk">
			<h2>Werkzeuge</h2>
			<div class="rows">
				{#each modules as module, index (module.id)}
					<a class="lrow tool" href={module.path}>
						<Icon name={module.icon} />
						<span class="n">{module.name}</span>
						<span class="s">{module.description}</span>
						<span class="tr"><span class="kbd">Alt {index + 2}</span></span>
					</a>
				{/each}
			</div>
		</section>

		{#if system}
			<div class="foot2">
				<span>Letzte Sicherung <b>{system.backup.last ? dayTime(system.backup.last.created_at) : 'noch keine'}</b></span>
				<span>Version <b>{system.version}</b></span>
			</div>
		{/if}
	</div>
</div>

<style>
	.unsaved {
		display: flex;
		gap: 8px;
		margin: 0 0 28px;
		color: var(--critical);
	}
	.unsaved a {
		text-decoration: underline;
	}
	.first {
		margin-top: 8px;
	}
	.desk {
		grid-template-columns: 1fr 1fr 1fr auto;
	}
	.run {
		grid-template-columns: 12px minmax(0, 1fr) 160px 90px;
	}
	.title {
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.strong {
		font-weight: 500;
	}
	.lead {
		margin-right: 8px;
	}
	.tool {
		grid-template-columns: 18px 170px minmax(0, 1fr) 60px;
	}
	.tool :global(.i) {
		color: var(--soft);
	}
	.none {
		padding: 14px 4px;
		color: var(--soft);
		border-bottom: 1px solid var(--line);
	}
	.none a {
		text-decoration: underline;
		text-decoration-color: var(--soft);
		text-underline-offset: 3px;
		margin-left: 6px;
	}
	.foot2 {
		margin-top: 36px;
		display: flex;
		gap: 28px;
		color: var(--soft);
	}
	.foot2 b {
		color: var(--soft);
		font-weight: 500;
	}
</style>
