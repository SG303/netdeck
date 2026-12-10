<script lang="ts">
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import { api } from '#lib/api.ts';
	import Icon from '#lib/components/Icon.svelte';
	import PageHeader from '#lib/components/PageHeader.svelte';
	import { setTitle } from '#lib/title.svelte.ts';
	import type { ModuleInfo } from '#lib/types.ts';

	// Embedded modules are static apps served unchanged under /apps/<id>/ and
	// shown in a same-origin frame inside the shell.
	const id = $derived(page.params.id);
	let module = $state<ModuleInfo | null>(null);

	onMount(async () => {
		const modules = await api.get<ModuleInfo[]>('/api/modules');
		module = modules.find((m) => m.id === id && m.kind === 'embedded') ?? null;
		setTitle(`${module?.name ?? 'Werkzeug'} – netdeck`);
	});
</script>

<PageHeader>
	{#snippet crumbs()}<b>{module?.name ?? ''}</b>{/snippet}
	{#snippet actions()}
		<a class="btn" href="/apps/{id}/" target="_blank" rel="noopener"><Icon name="external" />In eigenem Fenster öffnen</a>
	{/snippet}
</PageHeader>
<div class="cbar">
	<Icon name="info" />Der Rechner läuft unverändert eingebettet. Seine Eingaben bleiben in diesem Browser und sind nicht Teil der Sicherung.
</div>
{#if module}
	<iframe src="/apps/{id}/" title={module.name}></iframe>
{/if}

<style>
	.cbar {
		min-height: 40px;
		flex: none;
		display: flex;
		align-items: center;
		gap: 10px;
		padding: 0 12px 0 20px;
		border-bottom: 1px solid var(--line);
		color: var(--t3);
	}
	iframe {
		flex: 1;
		border: 0;
		width: 100%;
		background: #fff;
		border-radius: 0 0 8px 8px;
	}
</style>
