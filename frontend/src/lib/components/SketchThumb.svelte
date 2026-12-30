<script lang="ts">
	// Previews are light like paper. In the dark theme they turn dark the way Excalidraw
	// does it, unless the sketch contains pictures, which would show in false colours.
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { theme } from '../theme.svelte';

	let { src, images, eager = false }: { src: string | null; images: boolean; eager?: boolean } = $props();
</script>

<span class="thumb">
	<span class="paper" class:dark={theme() === 'dark' && !images}>
		{#if src}
			<img {src} alt="" loading={eager ? 'eager' : 'lazy'} decoding="async" draggable="false" />
		{:else}
			{tr.sketch.noPreview}
		{/if}
	</span>
</span>

<style>
	.thumb {
		display: block;
		aspect-ratio: 16 / 10;
		overflow: hidden;
		border-radius: 6px;
		outline: 1px solid var(--line-strong);
	}
	.paper {
		display: grid;
		place-items: center;
		width: 100%;
		height: 100%;
		background: #fff;
		color: #5d5f59;
		font-size: 12px;
	}
	.paper.dark {
		filter: invert(0.93) hue-rotate(180deg);
	}
	img {
		width: 100%;
		height: 100%;
		min-height: 0;
		object-fit: contain;
	}
</style>
