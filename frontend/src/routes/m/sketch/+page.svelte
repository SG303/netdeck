<script lang="ts">
	// All sketches as pictures, newest change first (issue #54).
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { onMount, tick } from 'svelte';
	import { goto, snapshot } from '$app/navigation';
	import { api, ApiError } from '#lib/api.ts';
	import Icon from '#lib/components/Icon.svelte';
	import PageHeader from '#lib/components/PageHeader.svelte';
	import { onReconnect, subscribe } from '#lib/events.svelte.ts';
	import { dayTime, plural } from '#lib/format.ts';
	import { setTitle } from '#lib/title.svelte.ts';
	import SketchThumb from '#lib/components/SketchThumb.svelte';
	import { needPreview, previewOf, type SketchCard } from '#lib/sketches.svelte.ts';
	import { loadEditor } from './load';
	import { CLIENT, newId, type Saved } from './model';

	const IMPORT_LIMIT = 50 * 1024 * 1024;

	let items = $state.raw<SketchCard[]>([]);
	let customers = $state.raw<string[]>([]);
	let q = $state('');
	let customer = $state('');
	let loaded = $state(false);
	let error = $state('');
	let importing = $state(false);
	let importError = $state('');
	let search = $state<HTMLInputElement>();
	let picker = $state<HTMLInputElement>();
	let list = $state<HTMLElement>();
	let sequence = 0;
	let timer: ReturnType<typeof setTimeout> | undefined;
	let scroll: number | null = null;

	const filtered = $derived(Boolean(q.trim() || customer));

	// The way back shows the list as it was left.
	snapshot({
		id: 'sketch.list',
		capture: () => ({ q, customer, scroll: list?.scrollTop ?? 0 }),
		restore(left) {
			({ q, customer, scroll } = left);
			void load();
		}
	});

	async function load() {
		const mine = ++sequence;
		try {
			const [found, names] = await Promise.all([
				api.get<SketchCard[]>(`/api/m/sketch/entries?${new URLSearchParams({ q, customer })}`),
				api.get<string[]>('/api/m/sketch/customers')
			]);
			if (mine !== sequence) return;
			items = found;
			found.forEach(needPreview);
			customers = names;
			error = '';
			if (scroll !== null && list) {
				await tick();
				list.scrollTop = scroll;
				scroll = null;
			}
		} catch (e) {
			if (mine === sequence) error = e instanceof ApiError ? e.message : tr.common.loadingFailed;
		} finally {
			if (mine === sequence) loaded = true;
		}
	}

	function later() {
		clearTimeout(timer);
		timer = setTimeout(() => void load(), 200);
	}

	async function importFile(file: File) {
		importError = '';
		importing = true;
		try {
			if (file.size > IMPORT_LIMIT) throw new ApiError(413, tr.sketch.fileLargerThan50Mb);
			const { readFile } = await loadEditor();
			const drawing = await readFile(file).catch(() => {
				throw new ApiError(422, tr.sketch.isNotAReadableExcalidraw(file.name));
			});
			if (!drawing.elements.length) throw new ApiError(422, tr.sketch.containsNoDrawing(file.name));
			const title = file.name.replace(/\.(excalidraw|json)$/i, '');
			const created = await api.post<Saved>('/api/m/sketch/entries', {
				id: newId(),
				title,
				client: CLIENT,
				...drawing
			});
			await goto(`/m/sketch/${created.id}`);
		} catch (e) {
			importError = e instanceof ApiError ? e.message : tr.sketch.importFailed;
		} finally {
			importing = false;
		}
	}

	onMount(() => {
		setTitle(() => tr.sketch.sketchesNetdeck);
		void load();
		search?.focus();
		const off = subscribe(['sketch.changed'], later);
		const offReconnect = onReconnect(later);
		return () => {
			clearTimeout(timer);
			off();
			offReconnect();
		};
	});
</script>

<PageHeader>
	{#snippet crumbs()}<b>{tr.common.sketches}</b>{/snippet}
	{#snippet actions()}
		<input
			bind:this={picker}
			type="file"
			accept=".excalidraw,.json"
			hidden
			aria-label={tr.sketch.excalidrawFile}
			onchange={(e) => {
				const file = e.currentTarget.files?.[0];
				e.currentTarget.value = '';
				if (file) void importFile(file);
			}}
		/>
		<button type="button" class="btn out" disabled={importing} onclick={() => picker?.click()}>
			<Icon name="upload" />{importing ? tr.sketch.importing : tr.common.import}
		</button>
		<a class="btn pri" href="/m/sketch/new"><Icon name="plus" />{tr.sketch.newSketch}</a>
	{/snippet}
</PageHeader>

<div class="page" bind:this={list}>
	<div class="body">
		<div class="bar">
			<label class="search">
				<Icon name="search" />
				<input
					bind:this={search}
					bind:value={q}
					oninput={later}
					onkeydown={(e) => e.key === 'Escape' && q && ((q = ''), void load())}
					placeholder={tr.common.searchTitleCustomerTextIn}
					aria-label={tr.common.searchSketches}
					spellcheck="false"
				/>
			</label>
			{#if customers.length}
				<select class="input" bind:value={customer} onchange={() => void load()} aria-label={tr.common.customer}>
					<option value="">{tr.common.allCustomers}</option>
					{#each customers as name (name)}<option value={name}>{name}</option>{/each}
				</select>
			{/if}
			{#if loaded && !error && items.length}
				<span class="count">{plural(items.length, tr.sketch.sketch, tr.sketch.sketches)}</span>
			{/if}
		</div>

		{#if importError}<p class="msg down" role="alert">{importError}</p>{/if}
		{#if error}
			<p class="msg down" role="alert">{error}</p>
		{:else if loaded && !items.length}
			<div class="blank">
				{#if filtered}
					<p>{tr.common.noSketchMatchesTheSearch}</p>
				{:else}
					<p>{tr.sketch.noSketchesYetDrawThe}</p>
					<a class="btn pri" href="/m/sketch/new"><Icon name="plus" />{tr.sketch.newSketch}</a>
				{/if}
			</div>
		{:else}
			<ul class="sheets" aria-label={tr.common.sketches}>
				{#each items as item, i (item.id)}
					<li>
						<a href="/m/sketch/{item.id}">
							<SketchThumb src={previewOf(item)} images={item.images} eager={i < 12} />
							<span class="title">{item.title || tr.common.untitled}</span>
							<span class="meta">
								<span>{dayTime(item.modified)}</span>
								{#if item.customer}<span class="customer">{item.customer}</span>{/if}
							</span>
						</a>
					</li>
				{/each}
			</ul>
		{/if}
	</div>
</div>

<style>
	.body {
		padding: 20px 28px 60px;
	}
	.bar {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 10px;
		margin-bottom: 22px;
	}
	.search {
		flex: 1 1 260px;
		max-width: 460px;
		display: flex;
		align-items: center;
		gap: 10px;
		height: 32px;
		padding: 0 10px;
		background: var(--field);
		border: 1px solid var(--line-strong);
		border-radius: 6px;
		color: var(--soft);
	}
	.search:focus-within {
		border-color: var(--accent);
	}
	.search input {
		flex: 1;
		min-width: 0;
		border: 0;
		outline: 0;
		background: none;
		color: var(--ink);
	}
	select.input {
		max-width: 220px;
	}
	.count {
		margin-left: auto;
		color: var(--soft);
	}
	.msg {
		padding: 0 0 16px;
	}
	.blank {
		padding: 32px 0;
		display: flex;
		flex-direction: column;
		align-items: flex-start;
		gap: 14px;
		color: var(--soft);
	}
	.sheets {
		list-style: none;
		padding: 0;
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
		gap: 26px 20px;
	}
	li {
		content-visibility: auto;
		contain-intrinsic-size: auto 200px;
		min-width: 0;
		/* Room for the outline, which content-visibility would cut off. */
		padding: 3px;
		margin: -3px;
	}
	.sheets a {
		display: flex;
		flex-direction: column;
		border-radius: 6px;
	}
	.sheets a :global(.thumb) {
		margin-bottom: 9px;
	}
	.sheets a:hover :global(.thumb) {
		outline: 2px solid var(--accent);
	}
	.title {
		font-weight: 500;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.meta {
		display: flex;
		justify-content: space-between;
		gap: 12px;
		margin-top: 2px;
		color: var(--soft);
		font-size: 12px;
		white-space: nowrap;
	}
	.customer {
		overflow: hidden;
		text-overflow: ellipsis;
		color: var(--soft);
	}
</style>
