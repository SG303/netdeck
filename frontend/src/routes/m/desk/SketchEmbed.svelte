<script module lang="ts">
	import type { SketchCard } from '#lib/sketches.svelte.ts';

	// Known sketches and picture sizes, so the text does not jump while the editor creates
	// its widgets again. Null: the sketch is gone.
	// Caches, not UI state.
	// eslint-disable-next-line svelte/prefer-svelte-reactivity
	const known = new Map<string, SketchCard | null>();
	// eslint-disable-next-line svelte/prefer-svelte-reactivity
	const sizes = new Map<string, { width: number; height: number }>();
</script>

<script lang="ts">
	// The current state of a sketch inside a note.
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { onMount, tick, untrack } from 'svelte';
	import { api, ApiError } from '#lib/api.ts';
	import Icon from '#lib/components/Icon.svelte';
	import { onReconnect, subscribe } from '#lib/events.svelte.ts';
	import { needPreview, previewOf } from '#lib/sketches.svelte.ts';
	import { theme } from '#lib/theme.svelte.ts';

	let {
		id,
		label,
		onopen,
		onresize
	}: { id: string; label: string; onopen: () => void; onresize: () => void } = $props();

	let card = $state.raw(untrack(() => known.get(id)));
	let failed = $state(false);
	const src = $derived(card ? previewOf(card) : null);
	const size = $derived(sizes.get(id));

	async function load() {
		try {
			card = await api.get<SketchCard>(`/api/m/sketch/entries/${id}/card`);
			failed = false;
			needPreview(card);
		} catch (e) {
			if (e instanceof ApiError && e.status === 404) card = null;
			else failed = true;
		}
		if (card !== undefined) known.set(id, card);
	}

	onMount(() => {
		void load();
		const offs = [
			subscribe(['sketch.changed'], (data) => {
				if ((data as { id: string }).id === id) void load();
			}),
			onReconnect(() => void load())
		];
		return () => offs.forEach((off) => off());
	});

	$effect(() => {
		void [card, failed];
		void tick().then(onresize);
	});
</script>

{#if card}
	<!-- Not in the tab order: Tab indents in the editor. The cursor on the line reveals the link. -->
	<button
		type="button"
		class="sketch"
		tabindex="-1"
		title={tr.desk.openSketch}
		aria-label={tr.desk.openSketch2(card.title || tr.common.untitled)}
		onmousedown={(event) => event.preventDefault()}
		onclick={onopen}
	>
		{#if src}
			<img
				{src}
				alt=""
				draggable="false"
				width={size?.width}
				height={size?.height}
				class:dark={theme() === 'dark' && !card.images}
				onload={(event) => {
					const img = event.currentTarget as HTMLImageElement;
					img.width = img.naturalWidth;
					img.height = img.naturalHeight;
					sizes.set(id, { width: img.width, height: img.height });
					onresize();
				}}
			/>
		{/if}
		<span class="name"><Icon name="sketch" />{card.title || tr.common.untitled}</span>
	</button>
{:else}
	<span class="note">
		<Icon name="sketch" />
		{#if card === null}{tr.common.sketchDeleted}{#if label}<span>{`«${label}»`}</span>{/if}
		{:else if failed}{tr.desk.sketchCouldNotBeLoaded}
		{:else}{label || tr.common.sketch}{/if}
	</span>
{/if}

<style>
	.sketch {
		display: inline-flex;
		flex-direction: column;
		max-width: 100%;
		margin: 6px 0;
		border: 1px solid var(--line-strong);
		border-radius: 8px;
		overflow: hidden;
		vertical-align: top;
		text-align: left;
		text-indent: 0;
	}
	.sketch:hover {
		border-color: var(--accent);
	}
	img {
		display: block;
		max-width: 100%;
		max-height: 520px;
		width: auto;
		height: auto;
		object-fit: contain;
		background: #fff;
	}
	img.dark {
		filter: invert(0.93) hue-rotate(180deg);
	}
	.name {
		display: flex;
		align-items: center;
		gap: 8px;
		padding: 6px 12px;
		font-size: 12.5px;
		line-height: 1.4;
		color: var(--soft);
	}
	img + .name {
		border-top: 1px solid var(--line);
	}
	.sketch:hover .name {
		color: var(--ink);
	}
	.note {
		display: inline-flex;
		align-items: center;
		gap: 8px;
		padding: 4px 12px;
		border: 1px dashed var(--line-strong);
		border-radius: 8px;
		font-size: 13px;
		text-indent: 0;
		color: var(--soft);
	}
	.note span {
		color: var(--soft);
	}
</style>
