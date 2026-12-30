<script lang="ts">
	// A filter as quiet text: its name while unset, the chosen value once set.
	// The real select lies on top, so keyboard and screen readers work as usual.
	import Icon from '#lib/components/Icon.svelte';

	let {
		label,
		all,
		options,
		value = $bindable(),
		onchange
	}: {
		label: string;
		all: string;
		options: { value: string; label: string }[];
		value: string;
		onchange?: () => void;
	} = $props();
</script>

<span class="pick" class:on={value}>
	<span class="text">{options.find((o) => o.value === value)?.label ?? (value || label)}</span>
	<Icon name="chevron-down" />
	<select bind:value onchange={() => onchange?.()} aria-label={label} title={label}>
		<option value="">{all}</option>
		{#each options as option (option.value)}<option value={option.value}>{option.label}</option>{/each}
	</select>
</span>

<style>
	.pick {
		position: relative;
		display: inline-flex;
		align-items: center;
		gap: 3px;
		min-width: 0;
		max-width: 180px;
		height: 24px;
		padding: 0 4px 0 6px;
		border-radius: 6px;
		color: var(--soft);
		font-size: 12px;
	}
	.pick:hover {
		background: var(--hover);
		color: var(--ink);
	}
	.pick.on {
		background: color-mix(in srgb, var(--accent) 12%, transparent);
		color: var(--accent);
		font-weight: 500;
	}
	.text {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.pick :global(.i) {
		flex: none;
		width: 12px;
		height: 12px;
	}
	select {
		position: absolute;
		inset: 0;
		width: 100%;
		appearance: none;
		border: 0;
		background: none;
		color: transparent;
		cursor: pointer;
	}
	option {
		background: var(--surface-2);
		color: var(--ink);
	}
	/* Chrome and Edge can draw the list like the other menus; others show their own. */
	@supports (appearance: base-select) {
		select,
		select::picker(select) {
			appearance: base-select;
		}
		select::picker-icon {
			display: none;
		}
		select::picker(select) {
			margin-top: 4px;
			padding: 4px;
			border: 1px solid var(--line-strong);
			border-radius: 8px;
			background: var(--surface-2);
			box-shadow: var(--shadow);
			font-size: 12.5px;
			font-weight: 400;
		}
		option {
			min-height: 26px;
			padding: 0 10px 0 6px;
			gap: 6px;
			border-radius: 5px;
			background: none;
		}
		option:hover,
		option:focus-visible {
			outline: 0;
			background: var(--hover);
		}
		option::checkmark {
			color: var(--accent);
		}
	}
</style>
