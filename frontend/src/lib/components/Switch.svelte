<script lang="ts">
	let {
		checked = $bindable(false),
		label,
		disabled = false,
		onchange
	}: { checked?: boolean; label: string; disabled?: boolean; onchange?: (value: boolean) => void } = $props();
</script>

<button
	type="button"
	role="switch"
	class="sw"
	class:on={checked}
	aria-checked={checked}
	aria-label={label}
	{disabled}
	onclick={() => {
		checked = !checked;
		onchange?.(checked);
	}}
></button>

<style>
	.sw {
		width: 30px;
		height: 18px;
		border-radius: 999px;
		background: var(--surface-2);
		box-shadow: inset 0 0 0 1px var(--line-strong);
		position: relative;
		flex: none;
	}
	.sw::after {
		content: '';
		position: absolute;
		top: 2px;
		left: 2px;
		width: 14px;
		height: 14px;
		border-radius: 50%;
		background: var(--soft);
		transition: left 0.12s;
	}
	.sw.on {
		background: var(--accent);
	}
	.sw.on::after {
		left: 14px;
		background: var(--accent-on);
	}
	.sw:disabled {
		opacity: 0.45;
		cursor: not-allowed;
	}
</style>
