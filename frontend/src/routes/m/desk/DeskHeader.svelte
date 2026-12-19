<script lang="ts">
	// Shared header of the Desk views; Dashboard and Tasks join in later stages.
	import type { Snippet } from 'svelte';
	import Icon from '#lib/components/Icon.svelte';
	import PageHeader from '#lib/components/PageHeader.svelte';
	import { page } from '$app/state';
	import { deskKeys } from './shortcuts.svelte';

	const tabs = [
		{ href: '/m/desk', label: 'Notizen' },
		{ href: '/m/desk/tasks', label: 'Tasks' }
	];
	let { trail, tools, details = false }: { trail?: Snippet; tools?: Snippet; details?: boolean } = $props();
</script>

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
		<a class="btn out" href="/m/desk/note/new"><Icon name="note" />Neue Notiz</a>
		<button type="button" class="btn pri" onclick={() => (deskKeys.newTask = true)}>
			<Icon name="plus" />Neuer Task <span class="kbd">Alt+N</span>
		</button>
	{/snippet}
</PageHeader>

<style>
	.mod {
		font-weight: 600;
		color: var(--t1);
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
		color: var(--t2);
		box-shadow: inset 0 -2px 0 transparent;
	}
	.tabs a.on {
		color: var(--t1);
		box-shadow: inset 0 -2px 0 var(--accent);
	}
	.tabs a:hover {
		color: var(--t1);
	}
	.btn.pri .kbd {
		color: var(--on-accent);
		border-color: color-mix(in srgb, var(--on-accent) 40%, transparent);
	}
</style>
