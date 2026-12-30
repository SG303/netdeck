<script lang="ts">
	import Icon from './Icon.svelte';

	interface Item {
		label: string;
		icon: string;
		danger?: boolean;
		/** Set for an option that is switched on or off; the menu then stays open. */
		checked?: boolean;
		action: () => void;
	}

	let {
		items,
		title,
		icon = 'more',
		label = ''
	}: { items: Item[]; title: string; icon?: string; label?: string } = $props();
	const active = $derived(items.some((item) => item.checked));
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
		class="btn"
		class:sq={!label}
		class:out={label}
		class:active
		{title}
		aria-label={title}
		aria-haspopup="menu"
		aria-expanded={open}
		onclick={() => (open = !open)}><Icon name={icon} />{#if label}<span class="lbl">{label}</span>{/if}</button
	>
	{#if open}
		<div class="pop" role="menu">
			{#each items as item (item.label)}
				<button
					type="button"
					role={item.checked === undefined ? 'menuitem' : 'menuitemcheckbox'}
					aria-checked={item.checked}
					class:danger={item.danger}
					onclick={() => {
						if (item.checked === undefined) open = false;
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
	.active {
		background: color-mix(in srgb, var(--accent) 12%, transparent);
		color: var(--accent);
	}
	.pop {
		position: absolute;
		right: 0;
		top: 32px;
		z-index: 20;
		min-width: 190px;
		background: var(--surface);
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
		color: var(--ink);
		text-align: left;
		white-space: nowrap;
	}
	.pop button:hover {
		background: var(--hover);
	}
	.pop button :global(.i) {
		color: var(--soft);
	}
	.pop [aria-checked='false'] :global(.i) {
		visibility: hidden;
	}
	.pop [aria-checked='true'] :global(.i) {
		color: var(--accent);
	}
	.pop .danger {
		color: var(--critical);
	}
	.pop .danger :global(.i) {
		color: var(--critical);
	}
</style>
