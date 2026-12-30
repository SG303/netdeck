<script lang="ts">
	import type { Snippet } from 'svelte';
	import Icon from '#lib/components/Icon.svelte';
	import PageHeader from '#lib/components/PageHeader.svelte';
	import { page } from '$app/state';
	import { deskKeys } from './shortcuts.svelte';

	const tabs = [
		{ href: '/m/desk', label: 'Dashboard' },
		{ href: '/m/desk/notes', label: 'Notizen' },
		{ href: '/m/desk/tasks', label: 'Tasks' }
	];
	let { trail, tools, details = false }: { trail?: Snippet; tools?: Snippet; details?: boolean } = $props();
</script>

<div class="desk" class:trail>
<PageHeader {details}>
	{#snippet crumbs()}
		<a class="mod" href="/m/desk">Desk</a>
		{#if trail}{@render trail()}{:else}
			<nav class="tabs" aria-label="Desk">
				{#each tabs as tab (tab.href)}
					<a href={tab.href} class:on={page.url.pathname === tab.href} aria-current={page.url.pathname === tab.href ? 'page' : undefined}>{tab.label}</a>
				{/each}
			</nav>
		{/if}
	{/snippet}
	{#snippet actions()}
		{#if tools}{@render tools()}{/if}
		<a class="btn out" href="/m/desk/note/new" title="Neue Notiz  Alt+N"><Icon name="note" /><span class="lbl">Neue Notiz</span> <span class="kbd">Alt+N</span></a>
		<button type="button" class="btn out" title="Neuer Task  Alt+T" onclick={() => (deskKeys.newTask = true)}>
			<Icon name="plus" /><span class="lbl">Neuer Task</span> <span class="kbd">Alt+T</span>
		</button>
	{/snippet}
</PageHeader>
</div>

<style>
	.mod {
		font-weight: 600;
		color: var(--ink);
	}
	.tabs {
		display: flex;
		gap: 4px;
		margin-left: 18px;
	}
	.tabs a {
		height: 45px;
		display: inline-flex;
		align-items: center;
		padding: 0 8px;
		color: var(--soft);
		box-shadow: inset 0 -2px 0 transparent;
	}
	.tabs a.on {
		color: var(--ink);
		box-shadow: inset 0 -3px 0 var(--accent);
	}
	.tabs a:hover {
		color: var(--ink);
	}
	/* The width depends on the sidebar too, so measure the header, not the window.
	   The navigation keeps its place; first the shortcuts go, then the button texts. */
	.desk {
		flex: none;
		container: desk-header / inline-size;
		/* Its menus open over the content below. */
		position: relative;
		z-index: 5;
	}
	@container desk-header (max-width: 880px) {
		.kbd,
		.trail .lbl {
			display: none;
		}
	}
	@container desk-header (max-width: 780px) {
		.lbl {
			display: none;
		}
		.tabs {
			margin-left: 4px;
		}
	}
	@container desk-header (max-width: 500px) { .mod { display: none; } .tabs { margin-left: -6px; gap: 0; } .tabs a { padding: 0 6px; height: 34px; } }
</style>
