<script lang="ts">
	import { tr } from '#lib/i18n/index.svelte.ts';
	import Icon from './Icon.svelte';
	import Mark from './Mark.svelte';

	let { onretry, seconds }: { onretry: () => void; seconds: number } = $props();
</script>

<div class="offw">
	<div class="box">
		<Mark big />
		<h1>{tr.app.netdeckIsNotRunning}</h1>
		<p>
			{tr.app.startNetdeckFromTheStart}
		</p>
		<div class="act">
			<button type="button" class="btn pri" onclick={onretry}><Icon name="refresh" />{tr.app.checkAgain}</button>
			<span class="hint">{tr.app.nextAttemptInS(seconds)}</span>
		</div>
	</div>
</div>

<style>
	.offw {
		display: flex;
		align-items: center;
		justify-content: center;
		flex: 1;
		padding: 24px;
	}
	.box {
		max-width: 440px;
		display: flex;
		flex-direction: column;
		gap: 14px;
	}
	p {
		color: var(--soft);
		line-height: 1.55;
	}
	.act {
		display: flex;
		gap: 12px;
		align-items: center;
	}
</style>
