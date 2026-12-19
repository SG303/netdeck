<script lang="ts">
	import { toasts } from '../toast.svelte';
</script>

<div class="toasts" role="status" aria-live="polite">
	{#each toasts as t (t.id)}
		<div class="toast">
			{t.text}{#if t.link}<span class="sep">·</span><a href={t.link.href}>{t.link.label}</a>{/if}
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
		background: var(--raised);
		border: 1px solid var(--line-strong);
		border-radius: 6px;
		padding: 8px 12px;
		box-shadow: var(--shadow);
	}
	.sep {
		color: var(--t3);
		margin: 0 6px;
	}
	.toast a {
		color: var(--accent);
		font-weight: 500;
	}
	.toast a:hover {
		text-decoration: underline;
	}
</style>
