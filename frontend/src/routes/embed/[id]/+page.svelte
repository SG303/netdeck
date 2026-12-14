<script lang="ts">
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import { api } from '#lib/api.ts';
	import Icon from '#lib/components/Icon.svelte';
	import PageHeader from '#lib/components/PageHeader.svelte';
	import { setTitle } from '#lib/title.svelte.ts';
	import { ui } from '#lib/ui.svelte.ts';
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
		<a class="btn" aria-label="In eigenem Fenster öffnen" href="/apps/{id}/" target="_blank" rel="noopener"><Icon name="external" /><span>In eigenem Fenster öffnen</span></a>
	{/snippet}
</PageHeader>
{#if module}
	<iframe data-netdeck={ui.theme} src="/apps/{id}/" title={module.name}></iframe>
{/if}

<style>
	@media (max-width: 680px) {
		.btn span {
			display: none;
		}
	}
	iframe {
		flex: 1;
		border: 0;
		width: 100%;
		background: var(--surface);
		border-radius: 0 0 8px 8px;
	}
</style>
