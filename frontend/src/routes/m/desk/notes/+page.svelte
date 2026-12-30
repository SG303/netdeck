<script lang="ts">
	// Notes list with search (issue #25, decisions 27 and 28).
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { onMount, tick } from 'svelte';
	import { snapshot } from '$app/navigation';
	import { api, ApiError } from '#lib/api.ts';
	import Icon from '#lib/components/Icon.svelte';
	import { onReconnect, subscribe } from '#lib/events.svelte.ts';
	import { setTitle } from '#lib/title.svelte.ts';
	import DeskHeader from '../DeskHeader.svelte';
	import { changedAt } from '../format';
	import { KIND, KINDS, STATUS, type DeskSettings, type ListItem, type Project } from '../model';
	import Pick from '../Pick.svelte';

	let items = $state.raw<ListItem[]>([]);
	let hint = $state('');
	let error = $state('');
	let loaded = $state(false);
	let q = $state('');
	let kind = $state('');
	let type = $state('');
	let status = $state('');
	let customer = $state('');
	let project = $state('');
	let types = $state<string[]>([]);
	let customers = $state<string[]>([]);
	let projects = $state<Project[]>([]);
	let search = $state<HTMLInputElement>();
	let sequence = 0;

	async function load() {
		const mine = ++sequence;
		const params = new URLSearchParams({ q, kind, type, status, customer, project });
		try {
			const result = await api.get<{ items: ListItem[]; hint: string }>(`/api/m/desk/entries?${params}`);
			if (mine !== sequence) return;
			items = result.items;
			hint = result.hint;
			error = '';
			await returnTo();
		} catch (e) {
			if (mine === sequence) error = e instanceof ApiError ? e.message : tr.common.loadingFailed;
		} finally {
			if (mine === sequence) loaded = true;
		}
	}

	// The way back shows the list as it was left: search, filters, position and the opened note.
	let list = $state<HTMLElement>();
	let opened = '';
	let position: { scroll: number; opened: string } | null = null;
	snapshot({
		id: 'desk.notes',
		capture: () => ({ q, kind, type, status, customer, project, scroll: list?.scrollTop ?? 0, opened }),
		restore(left) {
			({ q, kind, type, status, customer, project } = left);
			position = { scroll: left.scroll, opened: left.opened };
			void load();
		}
	});

	async function returnTo() {
		if (!position || !list) return;
		const { scroll, opened: id } = position;
		position = null;
		await tick();
		list.scrollTop = scroll;
		if (id) list.querySelector<HTMLElement>(`[data-id="${CSS.escape(id)}"]`)?.focus({ preventScroll: true });
	}

	async function loadChoices() {
		const [settings, names, list] = await Promise.all([
			api.get<DeskSettings>('/api/m/desk/settings'),
			api.get<string[]>('/api/m/desk/customers'),
			api.get<Project[]>('/api/m/desk/projects')
		]);
		types = settings.types;
		customers = names;
		projects = list;
	}

	function refresh() {
		void load();
		void loadChoices();
	}

	let timer: ReturnType<typeof setTimeout> | undefined;
	function typed() {
		position = null;
		clearTimeout(timer);
		timer = setTimeout(() => void load(), 200);
	}

	onMount(() => {
		setTitle(() => tr.desk.deskNetdeck);
		refresh();
		search?.focus();
		const off = subscribe(['desk.changed', 'desk.settings'], refresh);
		const offReconnect = onReconnect(refresh);
		return () => {
			clearTimeout(timer);
			off();
			offReconnect();
		};
	});

	const statuses = $derived(
		kind === 'task' ? ['open', 'waiting', 'done'] : kind === 'note' ? ['active', 'closed'] : Object.keys(STATUS)
	);
	const filtered = $derived(Boolean(q || kind || type || status || customer || project));
	const kindIcon = (item: ListItem) => (item.kind === 'task' ? 'check' : item.project ? 'folder' : 'note');
</script>

<DeskHeader />

<div class="page" bind:this={list}>
	<div class="list">
		<header class="top">
			<h1>{tr.common.notes}</h1>
			{#if loaded && !hint}<span class="count">{items.length} {filtered ? tr.desk.matches : tr.desk.entries}</span>{/if}
		</header>

		<label class="search">
			<Icon name="search" />
			<input
				bind:this={search}
				bind:value={q}
				oninput={typed}
				onkeydown={(e) => e.key === 'Escape' && q && ((q = ''), void load())}
				placeholder={tr.desk.searchTitleTextCustomerTicket}
				aria-label={tr.desk.searchNotes}
				spellcheck="false"
			/>
			{#if q}
				<button
					type="button"
					class="btn sq"
					aria-label={tr.desk.clearSearch}
					onclick={() => {
						q = '';
						void load();
						search?.focus();
					}}><Icon name="x" /></button
				>
			{/if}
		</label>

		<div class="filters">
			<Pick
				label={tr.desk.kind}
				all={q.trim() ? tr.desk.allKinds : tr.desk.notesAndTaskNotes}
				options={KINDS}
				bind:value={kind}
				onchange={() => ((status = ''), void load())}
			/>
			<Pick label={tr.common.type} all={tr.desk.allTypes} options={types.map((name) => ({ value: name, label: name }))} bind:value={type} onchange={load} />
			<Pick label={tr.common.status} all={tr.desk.anyStatus} options={statuses.map((key) => ({ value: key, label: STATUS[key] }))} bind:value={status} onchange={load} />
			<Pick label={tr.common.customer} all={tr.common.allCustomers} options={customers.map((name) => ({ value: name, label: name }))} bind:value={customer} onchange={load} />
			<Pick label={tr.common.project} all={tr.desk.allProjects} options={projects.map((p) => ({ value: p.id, label: p.title }))} bind:value={project} onchange={load} />
		</div>

		{#if error}
			<p class="msg down" role="alert">{error}</p>
		{:else if hint}
			<p class="msg">{hint}</p>
		{:else if loaded && !items.length}
			<div class="empty">
				{#if filtered}
					<p>{tr.desk.noNoteMatchesTheSearch}</p>
				{:else}
					<p>{tr.desk.noNotesYetCreateThe}</p>
					<a class="btn pri" href="/m/desk/note/new"><Icon name="note" />{tr.desk.newNote}</a>
				{/if}
			</div>
		{:else if items.length}
			<div class="table" role="table" aria-label={tr.common.notes}>
				<div class="head" role="row">
					<span role="columnheader">{tr.desk.kind}</span>
					<span role="columnheader">{tr.common.customer}</span>
					<span role="columnheader">{tr.desk.titleAndText}</span>
					<span role="columnheader">{tr.common.status}</span>
					<span role="columnheader" class="tr">{tr.common.changed}</span>
				</div>
				{#each items as item (item.id)}
					<a
						class="row"
						role="row"
						data-id={item.id}
						href={item.date ? `/m/desk?day=${item.date}&from=notes` : `/m/desk/note/${item.id}?from=notes`}
						onclick={() => (opened = item.id)}
					>
						<span class="kind" role="cell"><Icon name={kindIcon(item)} />{KIND[item.kind]}</span>
						<span role="cell">{#if item.customer}<span class="tag">{item.customer}</span>{/if}</span>
						<span class="main" role="cell">
							<span class="title">
								<b>
									{#if item.title_marks.length}
										{#each item.title_marks as seg, i (i)}{#if seg.hit}<mark>{seg.text}</mark>{:else}{seg.text}{/if}{/each}
									{:else}{item.title}{/if}
								</b>
								{#if item.ticket || item.type}<span class="ticket">{item.ticket || item.type}</span>{/if}
							</span>
							{#if item.excerpt.length}
								<span class="excerpt">
									{#each item.excerpt as seg, i (i)}{#if seg.hit}<mark>{seg.text}</mark>{:else}{seg.text}{/if}{/each}
								</span>
							{/if}
						</span>
						<span class="status" class:done={item.status === 'closed' || item.status === 'done'} role="cell">
							<Icon name={item.status === 'closed' || item.status === 'done' ? 'check' : 'activity'} />{STATUS[item.status] ?? ''}
						</span>
						<span class="when tr" role="cell">{changedAt(item.modified)}</span>
					</a>
				{/each}
			</div>
		{/if}
	</div>
</div>

<style>
	.list {
		padding: 28px 28px 60px;
	}
	.top {
		display: flex;
		align-items: baseline;
		gap: 10px;
		margin-bottom: 16px;
	}
	.count {
		color: var(--soft);
	}
	.search {
		display: flex;
		align-items: center;
		gap: 10px;
		height: 38px;
		padding: 0 6px 0 12px;
		background: var(--field);
		border: 1px solid var(--line-strong);
		border-radius: 8px;
		color: var(--soft);
	}
	.search:focus-within {
		border-color: var(--accent);
		box-shadow: 0 0 0 3px color-mix(in srgb, var(--accent) 18%, transparent);
	}
	.search input {
		flex: 1;
		min-width: 0;
		height: 100%;
		border: 0;
		outline: 0;
		background: none;
		font-size: 14px;
		color: var(--ink);
	}
	.filters {
		display: flex;
		flex-wrap: wrap;
		gap: 4px;
		margin: 10px 0 14px;
	}
	.msg {
		color: var(--soft);
		padding: 18px 0;
	}
	.empty {
		padding: 48px 0;
		display: flex;
		flex-direction: column;
		align-items: flex-start;
		gap: 14px;
		color: var(--soft);
	}
	.table {
		margin: 0 -28px;
		border-top: 1px solid var(--line);
	}
	.head,
	.row {
		display: grid;
		grid-template-columns: 100px 180px minmax(0, 1fr) 120px 120px;
		gap: 16px;
		align-items: center;
		padding: 0 28px;
	}
	.head {
		height: 34px;
		color: var(--soft);
		font-size: 12px;
		border-bottom: 1px solid var(--line);
	}
	.row {
		min-height: 64px;
		padding-block: 12px;
		border-bottom: 1px solid var(--line);
	}
	.row:hover {
		background: var(--hover);
	}
	.row:focus-visible {
		outline-offset: -2px;
		border-radius: 0;
	}
	.kind,
	.status {
		display: inline-flex;
		align-items: center;
		gap: 8px;
		color: var(--soft);
	}
	.status :global(.i) {
		color: var(--good);
	}
	.status.done :global(.i) {
		color: var(--soft);
	}
	.tag {
		font-size: 11px;
		font-weight: 600;
		letter-spacing: 0.02em;
		color: var(--soft);
		border: 1px solid var(--line-strong);
		border-radius: 4px;
		padding: 1px 5px;
	}
	.main {
		display: flex;
		flex-direction: column;
		gap: 4px;
		min-width: 0;
	}
	.title {
		display: flex;
		align-items: baseline;
		gap: 10px;
		min-width: 0;
	}
	.title b {
		font-weight: 600;
		font-size: 14px;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.ticket {
		color: var(--soft);
		font-size: 12px;
		white-space: nowrap;
	}
	.excerpt {
		color: var(--soft);
		line-height: 1.5;
		display: -webkit-box;
		-webkit-line-clamp: 2;
		line-clamp: 2;
		-webkit-box-orient: vertical;
		overflow: hidden;
	}
	mark {
		background: color-mix(in srgb, var(--warn) 26%, transparent);
		color: var(--ink);
		border-radius: 2px;
	}
	.when {
		color: var(--soft);
		white-space: nowrap;
	}
	@media (max-width: 1100px) {
		.head {
			display: none;
		}
		.row {
			grid-template-columns: minmax(0, 1fr) auto;
		}
		.kind,
		.row > span:nth-child(2),
		.status {
			display: none;
		}
	}
</style>
