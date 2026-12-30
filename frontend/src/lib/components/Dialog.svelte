<script lang="ts">
	import type { Snippet } from 'svelte';

	let {
		open = $bindable(false),
		title,
		children,
		actions,
		wide = false
	}: { open?: boolean; title: string; children: Snippet; actions?: Snippet; wide?: boolean } = $props();

	let dialog = $state<HTMLDialogElement>();

	$effect(() => {
		if (!dialog) return;
		if (open && !dialog.open) dialog.showModal();
		if (!open && dialog.open) dialog.close();
	});
</script>

<dialog bind:this={dialog} class:wide onclose={() => (open = false)} aria-label={title}>
	{#if open}
		<h3>{title}</h3>
		<div class="body">{@render children()}</div>
		{#if actions}<div class="actions">{@render actions()}</div>{/if}
	{/if}
</dialog>

<style>
	dialog {
		margin: auto;
		width: min(440px, calc(100vw - 32px));
		background: var(--surface);
		color: var(--ink);
		border: 1px solid var(--line-strong);
		border-radius: 8px;
		padding: 18px 18px 14px;
		box-shadow: var(--shadow);
	}
	dialog.wide {
		width: min(1000px, calc(100vw - 32px));
		height: min(640px, calc(100vh - 48px));
		padding: 0;
	}
	dialog.wide[open] {
		display: flex;
		flex-direction: column;
	}
	dialog.wide h3 {
		padding: 14px 20px;
		border-bottom: 1px solid var(--line);
	}
	dialog.wide .body {
		flex: 1;
		min-height: 0;
		display: flex;
		flex-direction: column;
	}
	dialog::backdrop {
		background: rgba(0, 0, 0, 0.45);
	}
	h3 {
		font-size: 14px;
		font-weight: 600;
		margin-bottom: 8px;
	}
	.body {
		color: var(--soft);
		line-height: 1.5;
	}
	.actions {
		display: flex;
		justify-content: flex-end;
		gap: 8px;
		margin-top: 18px;
	}
	dialog.wide .actions {
		margin: 0;
		padding: 12px 16px;
		border-top: 1px solid var(--line);
	}
</style>
