<script lang="ts">
	import { dismiss, toasts } from '../toast.svelte';
</script>

<div class="toasts" role="status" aria-live="polite">
	{#each toasts as t (t.id)}
		<div class="toast">
			{t.text}{#if t.link}<span class="sep">·</span>{#if 'href' in t.link}<a href={t.link.href}>{t.link.label}</a>{:else}
				{@const { label, action } = t.link}
				<button
					type="button"
					onclick={() => {
						dismiss(t.id);
						action();
					}}>{label}</button
				>{/if}{/if}
		</div>
	{/each}
</div>

<style>
	.toasts {
		position: fixed;
		right: 20px;
		bottom: 20px;
		display: flex;
		flex-direction: column;
		gap: 8px;
		z-index: 50;
	}
	.toast {
		background: var(--surface-2);
		border: 1px solid var(--line-strong);
		border-radius: 6px;
		padding: 8px 12px;
		box-shadow: var(--shadow);
	}
	.sep {
		color: var(--soft);
		margin: 0 6px;
	}
	.toast :is(a, button) {
		color: var(--accent);
		font-weight: 500;
	}
	.toast :is(a, button):hover {
		text-decoration: underline;
	}
</style>
