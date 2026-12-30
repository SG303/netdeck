<script lang="ts">
	import Icon from './Icon.svelte';
	import Mark from './Mark.svelte';

	let { onretry, seconds }: { onretry: () => void; seconds: number } = $props();
</script>

<div class="offw">
	<div class="box">
		<Mark big />
		<h1>netdeck läuft nicht</h1>
		<p>
			Starte netdeck über das Startmenü (Windows) oder das App-Menü (Linux). Solange netdeck nicht läuft, wird nicht gemessen.
			Offene Sitzungen laufen danach weiter, die Lücke erscheint als «nicht gemessen».
		</p>
		<div class="act">
			<button type="button" class="btn pri" onclick={onretry}><Icon name="refresh" />Erneut prüfen</button>
			<span class="hint">Nächster Versuch in {seconds} s</span>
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
