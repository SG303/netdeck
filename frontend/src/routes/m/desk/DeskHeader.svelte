<script lang="ts">
	// Shared header of the Desk views; Dashboard and Tasks join in later stages.
	import type { Snippet } from 'svelte';
	import Icon from '#lib/components/Icon.svelte';
	import PageHeader from '#lib/components/PageHeader.svelte';

	let { trail, tools, details = false }: { trail?: Snippet; tools?: Snippet; details?: boolean } = $props();
</script>

<PageHeader {details}>
	{#snippet crumbs()}
		<a class="mod" href="/m/desk">Desk</a>
		{#if trail}{@render trail()}{:else}
			<nav class="tabs" aria-label="Desk">
				<a href="/m/desk" class="on" aria-current="page">Notizen</a>
			</nav>
		{/if}
	{/snippet}
	{#snippet actions()}
		{#if tools}{@render tools()}{/if}
		<a class="btn out" href="/m/desk/note/new"><Icon name="note" />Neue Notiz</a>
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
</style>
