<script lang="ts">
	import { localModule, tr } from '#lib/i18n/index.svelte.ts';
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
	let served = $state.raw<ModuleInfo | null>(null);
	const module = $derived(served && localModule(served));

	let frame = $state<HTMLIFrameElement>();
	let shown = ui.language;

	// The app takes its language when it starts. It keeps every input in the browser at once,
	// so it can start again; only the open tab has to be put back.
	$effect(() => {
		if (ui.language === shown || !frame) return;
		shown = ui.language;
		const app = frame;
		const tab = app.contentDocument?.querySelector('[role="tab"][aria-selected="true"]')?.id;
		if (tab) app.addEventListener('load', () => app.contentDocument?.getElementById(tab)?.click(), { once: true });
		app.contentWindow?.location.reload();
	});

	onMount(async () => {
		const modules = await api.get<ModuleInfo[]>('/api/modules');
		served = modules.find((m) => m.id === id && m.kind === 'embedded') ?? null;
		setTitle(() => `${module?.name ?? tr.app.tool} – netdeck`);
	});
</script>

<PageHeader>
	{#snippet crumbs()}<b>{module?.name ?? ''}</b>{/snippet}
	{#snippet actions()}
		<a class="btn" aria-label={tr.app.openInItsOwnWindow} href="/apps/{id}/" target="_blank" rel="noopener"><Icon name="external" /><span>{tr.app.openInItsOwnWindow}</span></a>
	{/snippet}
</PageHeader>
{#if module}
	<iframe bind:this={frame} data-netdeck={ui.theme} data-language={ui.language} src="/apps/{id}/" title={module.name}></iframe>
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
