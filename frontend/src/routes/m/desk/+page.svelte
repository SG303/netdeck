<script lang="ts">
	// Notes list with search (issue #25, decisions 27 and 28). Becomes the
	// "Notizen" view once the dashboard is the module home (stage 3).
	import { onMount } from 'svelte';
	import { api, ApiError } from '#lib/api.ts';
	import Icon from '#lib/components/Icon.svelte';
	import { onReconnect, subscribe } from '#lib/events.svelte.ts';
	import { setTitle } from '#lib/title.svelte.ts';
	import DeskHeader from './DeskHeader.svelte';
	import { changedAt } from './format';
	import { KIND, STATUS, type DeskSettings, type ListItem, type Project } from './model';

	let items = $state<ListItem[]>([]);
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
		} catch (e) {
			if (mine === sequence) error = e instanceof ApiError ? e.message : 'Laden fehlgeschlagen.';
		} finally {
			if (mine === sequence) loaded = true;
		}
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
		clearTimeout(timer);
		timer = setTimeout(() => void load(), 200);
	}

	onMount(() => {
		setTitle('Desk – netdeck');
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

<div class="page">
	<div class="list">
		<header class="top">
			<h1>Notizen</h1>
			{#if loaded && !hint}<span class="count">{items.length} {filtered ? 'Treffer' : 'Einträge'}</span>{/if}
		</header>

		<label class="search">
			<Icon name="search" />
			<input
				bind:this={search}
				bind:value={q}
				oninput={typed}
				onkeydown={(e) => e.key === 'Escape' && q && ((q = ''), void load())}
				placeholder="Suchen: Titel, Text, Kunde, Ticket, IP …"
				aria-label="Notizen durchsuchen"
				spellcheck="false"
			/>
			{#if q}
				<button
					type="button"
					class="btn sq"
					aria-label="Suche leeren"
					onclick={() => {
						q = '';
						void load();
						search?.focus();
					}}><Icon name="x" /></button
				>
			{/if}
		</label>

		<div class="filters">
			<select class="input" bind:value={kind} onchange={() => ((status = ''), void load())} aria-label="Art">
				<option value="">Notizen und Task-Notizen</option>
				<option value="note">Notizen</option>
				<option value="task">Task-Notizen</option>
				<option value="daily">Tagesnotizen</option>
			</select>
			<select class="input" bind:value={type} onchange={load} aria-label="Typ">
				<option value="">Alle Typen</option>
				{#each types as name (name)}<option value={name}>{name}</option>{/each}
			</select>
			<select class="input" bind:value={status} onchange={load} aria-label="Status">
				<option value="">Jeder Status</option>
				{#each statuses as key (key)}<option value={key}>{STATUS[key]}</option>{/each}
			</select>
			<select class="input" bind:value={customer} onchange={load} aria-label="Kunde">
				<option value="">Alle Kunden</option>
				{#each customers as name (name)}<option value={name}>{name}</option>{/each}
			</select>
			<select class="input" bind:value={project} onchange={load} aria-label="Projekt">
				<option value="">Alle Projekte</option>
				{#each projects as p (p.id)}<option value={p.id}>{p.title}</option>{/each}
			</select>
		</div>

		{#if error}
			<p class="msg down" role="alert">{error}</p>
		{:else if hint}
			<p class="msg">{hint}</p>
		{:else if loaded && !items.length}
			<div class="empty">
				{#if filtered}
					<p>Keine Notiz passt zur Suche oder zu den Filtern.</p>
				{:else}
					<p>Noch keine Notizen. Lege die erste an, zum Beispiel für ein Kundengespräch.</p>
					<a class="btn pri" href="/m/desk/note/new"><Icon name="note" />Neue Notiz</a>
				{/if}
			</div>
		{:else if items.length}
			<div class="table" role="table" aria-label="Notizen">
				<div class="head" role="row">
					<span role="columnheader">Art</span>
					<span role="columnheader">Kunde</span>
					<span role="columnheader">Titel und Text</span>
					<span role="columnheader">Status</span>
					<span role="columnheader" class="tr">Geändert</span>
				</div>
				{#each items as item (item.id)}
					<a class="row" role="row" href="/m/desk/note/{item.id}">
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
		color: var(--t3);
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
		color: var(--t3);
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
		color: var(--t1);
	}
	.filters {
		display: flex;
		flex-wrap: wrap;
		gap: 8px;
		margin: 12px 0 18px;
	}
	.filters select {
		width: auto;
		max-width: 220px;
	}
	.msg {
		color: var(--t2);
		padding: 18px 0;
	}
	.empty {
		padding: 48px 0;
		display: flex;
		flex-direction: column;
		align-items: flex-start;
		gap: 14px;
		color: var(--t2);
	}
	.table {
		margin: 0 -28px;
		border-top: 1px solid var(--line);
	}
	.head,
	.row {
		display: grid;
		grid-template-columns: 130px 90px minmax(0, 1fr) 140px 110px;
		gap: 16px;
		align-items: center;
		padding: 0 28px;
	}
	.head {
		height: 34px;
		color: var(--t3);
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
		color: var(--t2);
	}
	.status :global(.i) {
		color: var(--up);
	}
	.status.done :global(.i) {
		color: var(--t3);
	}
	.tag {
		font-size: 11px;
		font-weight: 600;
		letter-spacing: 0.02em;
		color: var(--t2);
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
		color: var(--t3);
		font-size: 12px;
		white-space: nowrap;
	}
	.excerpt {
		color: var(--t2);
		line-height: 1.5;
		display: -webkit-box;
		-webkit-line-clamp: 2;
		line-clamp: 2;
		-webkit-box-orient: vertical;
		overflow: hidden;
	}
	mark {
		background: color-mix(in srgb, var(--warn) 26%, transparent);
		color: var(--t1);
		border-radius: 2px;
	}
	.when {
		color: var(--t2);
		white-space: nowrap;
	}
	@media (max-width: 900px) {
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
