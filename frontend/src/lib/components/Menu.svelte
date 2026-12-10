<script lang="ts">
	import Icon from './Icon.svelte';

	interface Item {
		label: string;
		icon: string;
		danger?: boolean;
		action: () => void;
	}

	let { items, title }: { items: Item[]; title: string } = $props();
	let open = $state(false);
	let root = $state<HTMLDivElement>();

	$effect(() => {
		if (!open) return;
		const close = (e: Event) => {
			if (!root?.contains(e.target as Node)) open = false;
		};
		const esc = (e: KeyboardEvent) => e.key === 'Escape' && (open = false);
		document.addEventListener('pointerdown', close);
		document.addEventListener('keydown', esc);
		return () => {
			document.removeEventListener('pointerdown', close);
			document.removeEventListener('keydown', esc);
		};
	});
</script>

<div class="menu" bind:this={root}>
	<button
		type="button"
		class="btn sq"
		{title}
		aria-label={title}
		aria-haspopup="menu"
		aria-expanded={open}
		onclick={() => (open = !open)}><Icon name="more" /></button
	>
	{#if open}
		<div class="pop" role="menu">
			{#each items as item (item.label)}
				<button
					type="button"
					role="menuitem"
					class:danger={item.danger}
					onclick={() => {
						open = false;
						item.action();
					}}><Icon name={item.icon} />{item.label}</button
				>
			{/each}
		</div>
	{/if}
</div>

<style>
	.menu {
		position: relative;
	}
	.pop {
		position: absolute;
		right: 0;
		top: 32px;
		z-index: 20;
		min-width: 190px;
		background: var(--raised);
		border: 1px solid var(--line-strong);
		border-radius: 8px;
		padding: 4px;
		box-shadow: var(--shadow);
		display: flex;
		flex-direction: column;
	}
	.pop button {
		display: flex;
		align-items: center;
		gap: 8px;
		height: 30px;
		padding: 0 8px;
		border-radius: 5px;
		color: var(--t1);
		text-align: left;
	}
	.pop button:hover {
		background: var(--hover);
	}
	.pop button :global(.i) {
		color: var(--t3);
	}
	.pop .danger {
		color: var(--down);
	}
	.pop .danger :global(.i) {
		color: var(--down);
	}
</style>
