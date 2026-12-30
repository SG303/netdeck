<script lang="ts">
	// A dashboard section that remembers whether it is open, under its `id` (German for
	// historical reasons, it is stored in the browser).
	import type { Snippet } from 'svelte';
	import { untrack } from 'svelte';
	import Icon from '#lib/components/Icon.svelte';

	let {
		id,
		label,
		count,
		hint = '',
		closed = false,
		children
	}: { id: string; label: string; count: number; hint?: string; closed?: boolean; children: Snippet } = $props();

	const key = $derived(`netdeck.desk.dashboard.${id}`);
	let open = $state(untrack(read));

	function read(): boolean {
		try {
			return (localStorage.getItem(key) ?? (closed ? 'closed' : 'open')) === 'open';
		} catch {
			return !closed;
		}
	}

	function toggle() {
		open = !open;
		try {
			localStorage.setItem(key, open ? 'open' : 'closed');
		} catch {
			// Folding still works during this visit.
		}
	}
</script>

<section>
	<button type="button" class="heading" aria-expanded={open} onclick={toggle}>
		<Icon name={open ? 'chevron-down' : 'chevron-right'} />
		{label}
		<span class="n">{count}</span>
		{#if hint}<span class="hint">{hint}</span>{/if}
	</button>
	{#if open}{@render children()}{/if}
</section>

<style>
	section {
		border-top: 1px solid var(--line);
		padding-bottom: 10px;
	}
	section:first-child {
		border: 0;
	}
	/* Lines separate sections only; one under the last task would double up. */
	section :global(.task) {
		border-bottom: 0;
		border-radius: 6px;
	}
	.heading {
		display: flex;
		align-items: center;
		gap: 8px;
		width: 100%;
		min-height: 44px;
		padding: 0 6px;
		font-size: 14px;
		font-weight: 600;
	}
	.heading:hover {
		color: var(--accent);
	}
	.heading :global(.i),
	.n,
	.hint {
		color: var(--soft);
		font-size: 12px;
		font-weight: 400;
	}
	.hint {
		margin-left: auto;
	}
	@container tasks (max-width: 400px) {
		.hint {
			display: none;
		}
	}
</style>
