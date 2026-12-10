<script lang="ts">
	import type { Snippet } from 'svelte';
	import Icon from './Icon.svelte';
	import { saveUi, ui } from '../ui.svelte';

	let {
		crumbs,
		actions,
		details = false
	}: { crumbs: Snippet; actions?: Snippet; details?: boolean } = $props();
</script>

<div class="hdr">
	<button
		type="button"
		class="btn sq tg"
		class:sel={!ui.sidebarIcons}
		title="Seitenleiste: Symbole oder Text  Ctrl+B"
		aria-label="Seitenleiste umschalten"
		onclick={() => {
			ui.sidebarIcons = !ui.sidebarIcons;
			saveUi();
		}}><Icon name="panel-left" /></button
	>
	<div class="crumb">{@render crumbs()}</div>
	<div class="spacer"></div>
	{#if actions}{@render actions()}{/if}
	{#if details}
		<span class="vsep"></span>
		<button
			type="button"
			class="btn sq tr-tg"
			class:sel={ui.detailsOpen}
			title="Details ein/aus  Ctrl+Alt+B"
			aria-label="Details ein- oder ausblenden"
			aria-pressed={ui.detailsOpen}
			onclick={() => {
				ui.detailsOpen = !ui.detailsOpen;
				saveUi();
			}}><Icon name="panel-right" /></button
		>
	{/if}
</div>

<style>
	.tg {
		margin-left: -6px;
		margin-right: 4px;
	}
	.tr-tg {
		margin-right: -4px;
	}
</style>
