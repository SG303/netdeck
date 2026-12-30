<script lang="ts">
	// Chooses an existing sketch for a note.
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { untrack } from 'svelte';
	import { api, ApiError } from '#lib/api.ts';
	import Dialog from '#lib/components/Dialog.svelte';
	import Icon from '#lib/components/Icon.svelte';
	import SketchThumb from '#lib/components/SketchThumb.svelte';
	import { subscribe } from '#lib/events.svelte.ts';
	import { dayTime } from '#lib/format.ts';
	import { needPreview, previewOf, type SketchCard } from '#lib/sketches.svelte.ts';

	let { open = $bindable(false), onpick }: { open?: boolean; onpick: (sketch: SketchCard) => void } = $props();

	const LIMIT = 60;
	let q = $state('');
	let found = $state.raw<SketchCard[]>();
	let error = $state('');
	let sequence = 0;
	let timer: ReturnType<typeof setTimeout> | undefined;

	async function load() {
		const mine = ++sequence;
		try {
			const result = await api.get<SketchCard[]>(
				`/api/m/sketch/entries?${new URLSearchParams({ q, limit: String(LIMIT) })}`
			);
			if (mine !== sequence) return;
			found = result;
			result.forEach(needPreview);
			error = '';
		} catch (e) {
			if (mine === sequence) error = e instanceof ApiError ? e.message : tr.common.loadingFailed;
		}
	}

	$effect(() => {
		if (!open) return;
		untrack(() => {
			q = '';
			found = undefined;
			void load();
		});
		const off = subscribe(['sketch.changed'], typed);
		return () => {
			clearTimeout(timer);
			off();
		};
	});

	function typed() {
		clearTimeout(timer);
		timer = setTimeout(() => void load(), 200);
	}
</script>

<Dialog bind:open title={tr.desk.insertSketch} wide>
	<label class="search">
		<Icon name="search" />
		<!-- svelte-ignore a11y_autofocus -->
		<input
			bind:value={q}
			oninput={typed}
			placeholder={tr.common.searchTitleCustomerTextIn}
			aria-label={tr.common.searchSketches}
			spellcheck="false"
			autofocus
		/>
	</label>
	<div class="results">
		{#if error}
			<p class="down" role="alert">{error}</p>
		{:else if found && !found.length}
			<p>{q.trim() ? tr.common.noSketchMatchesTheSearch : tr.desk.noSketchesYet}</p>
		{:else if found}
			<ul aria-label={tr.common.sketches}>
				{#each found as sketch (sketch.id)}
					<li>
						<button
							type="button"
							onclick={() => {
								open = false;
								onpick(sketch);
							}}
						>
							<SketchThumb src={previewOf(sketch)} images={sketch.images} />
							<span class="title">{sketch.title || tr.common.untitled}</span>
							<span class="meta">{dayTime(sketch.modified)}{#if sketch.customer}<span>{sketch.customer}</span>{/if}</span>
						</button>
					</li>
				{/each}
			</ul>
			{#if found.length === LIMIT}<p class="hint">{tr.desk.theLatestSearchForOlder(LIMIT)}</p>{/if}
		{/if}
	</div>
</Dialog>

<style>
	.search {
		flex: none;
		display: flex;
		align-items: center;
		gap: 10px;
		height: 44px;
		padding: 0 20px;
		border-bottom: 1px solid var(--line);
		color: var(--soft);
	}
	.search input {
		flex: 1;
		min-width: 0;
		border: 0;
		outline: 0;
		background: none;
		color: var(--ink);
	}
	.results {
		flex: 1;
		min-height: 0;
		overflow: auto;
		padding: 20px;
	}
	ul {
		list-style: none;
		padding: 0;
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(190px, 1fr));
		gap: 20px 16px;
	}
	li {
		min-width: 0;
	}
	button {
		display: flex;
		flex-direction: column;
		width: 100%;
		text-align: left;
		color: var(--ink);
	}
	button:hover :global(.thumb) {
		outline: 2px solid var(--accent);
	}
	.title {
		margin-top: 8px;
		font-weight: 500;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.meta {
		display: flex;
		justify-content: space-between;
		gap: 10px;
		font-size: 12px;
		color: var(--soft);
		white-space: nowrap;
	}
	.meta span {
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.hint {
		margin-top: 18px;
	}
</style>
