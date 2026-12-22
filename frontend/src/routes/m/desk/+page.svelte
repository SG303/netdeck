<script lang="ts">
	import { onMount, tick } from 'svelte';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api, ApiError } from '#lib/api.ts';
	import Icon from '#lib/components/Icon.svelte';
	import { toast } from '#lib/toast.svelte.ts';
	import DeskHeader from './DeskHeader.svelte';
	import NoteEditor from './NoteEditor.svelte';
	import { watchDashboard, type Dashboard, type Focus } from './dashboard';
	import { changedAt, followUpLabel, isoDay, isDue } from './format';
	import { CLIENT } from './model';
	import { deskKeys } from './shortcuts.svelte';

	let data = $state.raw<Dashboard>();
	let journal = $state<{
		focus(line?: number): void;
		changeLine(index: number, expected: string, insert: string): boolean | undefined;
	}>();
	// Keep the date fixed while typing, even across midnight.
	const day = $derived.by(() => {
		const requested = page.url.searchParams.get('day');
		if (requested && !requested.startsWith('0000') && /^\d{4}-\d\d-\d\d$/.test(requested) && isoDay(new Date(requested + 'T12:00')) === requested) return requested;
		return isoDay(new Date());
	});
	const date = $derived(new Date(day + 'T12:00'));
	const dailyLink = $derived(page.url.searchParams.has('focus') || page.url.searchParams.has('day'));
	const key = 'netdeck.desk.dashboard.';
	function expanded(name: string) {
		try {
			return localStorage.getItem(key + name) !== 'closed';
		} catch {
			return true;
		}
	}
	let opened = $state<Record<string, boolean>>({});
	function show(name: string, open: boolean) {
		opened[name] = open;
		try {
			localStorage.setItem(key + name, open ? 'open' : 'closed');
		} catch {
			// Folding still works during this visit.
		}
	}
	function move(offset: number) {
		const next = new Date(date.getFullYear(), date.getMonth(), date.getDate() + offset);
		return `/m/desk?day=${isoDay(next)}`;
	}
	function focus(line?: number) {
		show('Tagesnotiz', true);
		void tick().then(() => journal?.focus(line));
	}

	watchDashboard<Dashboard>(false, (snapshot) => (data = snapshot));
	$effect(() => {
		if (dailyLink && day) show('Tagesnotiz', true);
	});
	function today() {
		const current = isoDay(new Date());
		if (day === current) focus();
		else void goto(`/m/desk?day=${current}&focus=daily`);
	}

	onMount(() => {
		deskKeys.focusToday = today;
		return () => { deskKeys.focusToday = undefined; };
	});

	async function change(item: Focus, op: 'toggle' | 'star') {
		const url = `/api/m/desk/entries/${item.entry.id}`;
		try {
			if (item.line === null) {
				await api.patch(url + '/task', {
					revision: item.entry.revision, client: CLIENT,
					...(op === 'toggle' ? { done: true } : { starred: false })
				});
			} else if (item.entry.date === day) {
				if (!journal?.changeLine(item.line, item.raw, item[op])) toast('Zeile geändert. Bitte zuerst speichern.');
			} else {
				await api.post(url + '/lines', { line: item.line, expected: item.raw, op, client: CLIENT });
			}
		} catch (error) {
			toast(error instanceof ApiError ? error.message : 'Änderung fehlgeschlagen.');
		}
	}
</script>

<DeskHeader />

{#snippet heading(name: string, count?: number)}
	<button type="button" class="heading" aria-expanded={opened[name] ?? expanded(name)}
		onclick={() => show(name, !(opened[name] ?? expanded(name)))}>
		<Icon name={(opened[name] ?? expanded(name)) ? 'chevron-down' : 'chevron-right'} />
		{name}
		{#if count !== undefined}<span>{count}</span>{:else}<span class="kbd">Alt+Q</span>{/if}
	</button>
{/snippet}

<div class="split">
	<div class="column">
		<div class="bar">
			{@render heading('Tagesnotiz')}
			{#if page.url.searchParams.get('from') === 'tasks'}
				<button class="btn" onclick={() => history.back()}>Zurück zu Tasks</button>
			{/if}
		</div>
		<div class="daily" class:closed={!(opened.Tagesnotiz ?? expanded('Tagesnotiz'))}>
			<div class="date">
				<h1>{date.toLocaleDateString('de-CH', { weekday: 'long', day: 'numeric', month: 'long' })} <span>{date.getFullYear()}</span></h1>
				<a class="btn out sq" href={move(-1)} aria-label="Vorheriger Tag">‹</a>
				<a class="btn out sq" href={move(1)} aria-label="Nächster Tag">›</a>
				<button type="button" class="btn out" onclick={today}>Heute</button>
			</div>
			{#key day}
				<NoteEditor bind:this={journal} id="daily" {day} />
			{/key}
		</div>
		{#if data}
			<section>
				{@render heading('Aktive Projekte', data.projects.length)}
				{#if opened['Aktive Projekte'] ?? expanded('Aktive Projekte')}
					{#each data.projects as project (project.entry.id)}
						<a class="project" href="/m/desk/note/{project.entry.id}">
							<div class="row"><Icon name="folder" /><b>{project.entry.title || 'Ohne Titel'}</b>
								<small>{project.entry.customer}</small><strong>{project.done} / {project.total}</strong></div>
							<div class="phases">
								{#each project.phases as phase, i (i)}
									<div><small>{phase.name} <span>{phase.done} / {phase.total}</span></small>
										<progress max={phase.total} value={phase.done} aria-label={phase.name}></progress></div>
								{/each}
							</div>
						</a>
					{:else}<p>Keine aktiven Projekte</p>{/each}
				{/if}
			</section>
		{/if}
	</div>
	<div class="rail">
		{#if data}
			<section>
				<div class="bar">{@render heading('Fokus', data.focus.length)}<a href="/m/desk/tasks?sel=focus">Zu Tasks ›</a></div>
				{#if opened.Fokus ?? expanded('Fokus')}
					{#each data.focus as item (`${item.entry.id}:${item.line}`)}
						{@const entry = item.entry}
						<div class="row task">
							<input type="checkbox" aria-label="Erledigt: {item.text}" onchange={(event) => {
								event.currentTarget.checked = false;
								void change(item, 'toggle');
							}} />
							<a href={entry.date ? `/m/desk?day=${entry.date}&line=${item.line}` : `/m/desk/note/${entry.id}${item.line === null ? '' : '?line=' + item.line}`}
								onclick={(event) => {
									if (entry.date === day && item.line !== null) {
										event.preventDefault();
										focus(item.line);
									}
								}}>
								{item.text}
								<small>{[entry.customer, item.line !== null && entry.title, item.line !== null && item.phase !== 'Allgemein' && item.phase, entry.ticket].filter(Boolean).join(' · ')}</small>
							</a>
							<button class="btn sq star" aria-label="Aus Fokus entfernen: {item.text}" onclick={() => change(item, 'star')}><Icon name="star" /></button>
						</div>
					{:else}<p>Mit dem Stern in Tasks setzt du deinen Fokus.</p>{/each}
				{/if}
			</section>
			<section>
				<div class="bar">{@render heading('Nachfassen', data.waiting.length)}
					{#if data.counts.due}<a class="warnc" href="/m/desk/tasks?sel=follow">{data.counts.due} fällig</a>{/if}
				</div>
				{#if opened.Nachfassen ?? expanded('Nachfassen')}
					{#each data.waiting as item (item.id)}
						<a class="row" href="/m/desk/note/{item.id}">
							<b>{item.title}</b><small>{item.customer}</small>
							<span class:warnc={isDue(item.follow_up)}>{item.follow_up ? followUpLabel(item.follow_up) : 'Ohne Datum'}</span>
						</a>
					{:else}<p>Keine wartenden Tasks</p>{/each}
				{/if}
			</section>
			{#each ['Liegengeblieben', 'Zuletzt bearbeitet'] as name (name)}
				{@const items = name === 'Liegengeblieben' ? data.stale : data.recent}
				<section>
					{@render heading(name, items.length)}
					{#if opened[name] ?? expanded(name)}
						{#each items as item (item.id)}
							<a class="row" href="/m/desk/note/{item.id}">
								<b>{item.title || 'Ohne Titel'}</b><small>{item.customer}</small>
								<small>{'days' in item && typeof item.days === 'number' ? `${item.days} Tage` : changedAt(item.modified)}</small>
							</a>
						{:else}<p>{name === 'Liegengeblieben' ? 'Keine seit 14 Tagen offenen Einträge' : 'Noch keine Einträge'}</p>{/each}
					{/if}
				</section>
			{/each}
		{/if}
	</div>
</div>

<style>
	.split { display: grid; grid-template-columns: 59% 1fr; min-height: 0; flex: 1; }
	.column, .rail { min-width: 0; overflow: auto; padding: 4px 32px 20px; }
	.column { display: flex; flex-direction: column; }
	.rail { padding-inline: 24px; border-left: 1px solid var(--line); background: color-mix(in srgb, var(--chrome) 30%, var(--surface)); }
	.daily { flex: 1; min-height: 310px; display: flex; flex-direction: column; }
	.closed { display: none; }
	.date, .row, .heading, .bar, small { display: flex; align-items: center; gap: 10px; }
	.date { margin-top: 5px; gap: 5px; flex-wrap: wrap; }
	h1 { margin-right: auto; font-size: 22px; letter-spacing: -.025em; }
	h1 span { font-weight: 400; color: var(--t3); }
	.date .sq { font-size: 21px; }
	section { border-top: 1px solid var(--line); padding-bottom: 14px; }
	.rail section:first-child { border: 0; }
	.heading { min-height: 48px; font-weight: 600; font-size: 14px; gap: 8px; }
	.heading :global(.i), .heading span, small, p, .bar a { color: var(--t2); font-size: 12px; font-weight: 400; }
	.bar { justify-content: space-between; }
	p { margin: 0 0 8px; }
	.row { min-height: 34px; padding: 5px 0; }
	.row b, .task a { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 450; }
	.row small { max-width: 40%; overflow: hidden; white-space: nowrap; }
	.task { min-height: 54px; }
	.task small { margin-top: 4px; max-width: 100%; }
	.task input { accent-color: var(--accent); }
	.star :global(.i) { fill: currentColor; color: var(--warn); }
	a:hover, .heading:hover { color: var(--accent); }
	.bar .warnc { color: var(--warn); }
	.project { display: block; padding-bottom: 10px; }
	.project b { font-weight: 550; }
	.phases { display: grid; grid-template-columns: repeat(auto-fit, minmax(110px, 1fr)); gap: 12px; }
	.phases small { justify-content: space-between; }
	progress { width: 100%; height: 6px; accent-color: var(--accent); }
	@media (max-width: 1050px) {
		.split { display: block; overflow: auto; }
		.column, .rail { padding-inline: 16px; overflow: visible; }
		.daily { flex: none; height: 52vh; }
	}
</style>
