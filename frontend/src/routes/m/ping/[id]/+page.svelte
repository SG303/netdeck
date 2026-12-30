<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { onMount, type Snippet } from 'svelte';
	import { api, ApiError, download } from '#lib/api.ts';
	import Dialog from '#lib/components/Dialog.svelte';
	import Icon from '#lib/components/Icon.svelte';
	import ImportPanel from '#lib/components/ImportPanel.svelte';
	import Menu from '#lib/components/Menu.svelte';
	import PageHeader from '#lib/components/PageHeader.svelte';
	import { toast } from '#lib/toast.svelte.ts';
	import TrendChart from '#lib/components/TrendChart.svelte';
	import { onReconnect, subscribe } from '#lib/events.svelte.ts';
	import { clock, date, dayTime, duration, secondsBetween } from '#lib/format.ts';
	import { requestNotificationPermission } from '#lib/notify.ts';
	import { loadSummary } from '#lib/ping.svelte.ts';
	import { SHOW_FIRST, backKey, byOutageStart, matches, splitBack } from '#lib/session.ts';
	import { setTitle } from '#lib/title.svelte.ts';
	import type { ParsePreview, PingEvent, SessionDetail, Target } from '#lib/types.ts';
	import { ui } from '#lib/ui.svelte.ts';
	import { SvelteSet } from 'svelte/reactivity';

	type Tab = 'overview' | 'targets' | 'events';

	const EVENTS_STEP = 200;

	const id = $derived(Number(page.params.id));
	let detail = $state.raw<SessionDetail | null>(null);
	let notFound = $state(false);
	let now = $state(new Date());
	let query = $state('');
	let filtering = $state(false);
	let collapsed = $state<Record<string, boolean>>({ before: true });
	let expanded = $state<Record<string, boolean>>({});
	let eventsLimit = $state(EVENTS_STEP);
	const seenBack = new SvelteSet<string>();
	let seenReady = false;

	// dialogs
	let confirmClose = $state(false);
	let confirmDelete = $state(false);
	let adding = $state(false);
	let addFormat = $state<'paste' | 'csv' | 'sshawk'>('paste');
	let addContent = $state('');
	let addPreview = $state<ParsePreview | null>(null);
	let addError = $state('');
	let busy = $state(false);

	const tab = $derived((page.url.searchParams.get('tab') as Tab | null) ?? 'overview');
	const s = $derived(detail?.session);
	const closed = $derived(s?.status === 'closed');
	const prep = $derived(s?.status === 'prep');
	const end = $derived(s?.closed_at ? new Date(s.closed_at) : now);
	const targets = $derived((detail?.targets ?? []).filter((t) => matches(t, query)));
	const group = (name: string) => targets.filter((t) => t.group === name);
	const missing = $derived(group('missing').sort(byOutageStart));
	const back = $derived(splitBack(group('back'), seenBack));
	const before = $derived(group('before'));
	const open = $derived(group('open'));
	const gapsSinceBaseline = $derived(
		(detail?.gaps ?? []).filter((g) => !s?.baseline_at || g.end > s.baseline_at)
	);
	const targetsById = $derived(new Map((detail?.targets ?? []).map((t) => [t.id, t])));
	const filteredEvents = $derived.by(() => {
		const list = detail?.events ?? [];
		const out: PingEvent[] = [];
		for (let i = list.length - 1; i >= 0; i--) {
			const e = list[i];
			if (e.kind === 'gap' || !query) {
				out.push(e);
			} else {
				const t = e.target_id ? targetsById.get(e.target_id) : undefined;
				if (t && matches(t, query)) out.push(e);
			}
		}
		return out;
	});

	let loading = false;
	let queued = false;
	async function load() {
		if (loading) {
			queued = true;
			return;
		}
		loading = true;
		try {
			const data = await api.get<SessionDetail>(`/api/m/ping/sessions/${id}`);
			if (!seenReady) {
				for (const t of data.targets) {
					const key = backKey(t);
					if (key) seenBack.add(key);
				}
				seenReady = true;
			}
			detail = data;
			now = new Date();
			notFound = false;
			setTitle(`${data.session.name} – netdeck`);
		} catch (e) {
			if (e instanceof ApiError && e.status === 404) notFound = true;
		} finally {
			loading = false;
			if (queued) {
				queued = false;
				setTimeout(() => void load(), 300);
			}
		}
	}

	onMount(() => {
		void load();
		const offChanged = subscribe(['ping.changed', 'ping.sessions'], (data) => {
			const event = data as { session: number; deleted?: boolean };
			if (event.session !== id) return;
			if (event.deleted) void goto('/m/ping');
			else void load();
		});
		let lastRoundLoad = 0;
		const offRound = subscribe(['ping.round'], (data) => {
			const event = data as { session: number };
			if (event.session !== id) return;
			// Preparation shows response times per round; otherwise refresh durations now and then.
			const every = detail?.session.status === 'prep' ? 900 : 10_000;
			if (Date.now() - lastRoundLoad > every) {
				lastRoundLoad = Date.now();
				void load();
			}
		});
		const offReconnect = onReconnect(() => void load());
		const tick = setInterval(() => (now = new Date()), 15_000);
		return () => {
			offChanged();
			offRound();
			offReconnect();
			clearInterval(tick);
		};
	});

	function setTab(next: Tab) {
		const url = new URL(page.url.href);
		if (next === 'overview') url.searchParams.delete('tab');
		else url.searchParams.set('tab', next);
		void goto(url);
	}

	function showFresh() {
		for (const t of back.fresh) {
			const key = backKey(t);
			if (key) seenBack.add(key);
		}
	}

	async function captureBaseline() {
		busy = true;
		try {
			await api.post(`/api/m/ping/sessions/${id}/baseline`);
			toast('Ausgangslage festgehalten');
			await load();
		} catch (e) {
			toast(e instanceof ApiError ? e.message : 'Fehlgeschlagen');
		} finally {
			busy = false;
		}
	}

	async function exportProtocol() {
		busy = true;
		try {
			await download(`/api/m/ping/sessions/${id}/export`, 'netdeck-protokoll.xlsx');
			toast('Protokoll exportiert');
		} catch (e) {
			toast(e instanceof ApiError ? e.message : 'Export fehlgeschlagen');
		} finally {
			busy = false;
		}
	}

	async function closeSession() {
		confirmClose = false;
		await api.post(`/api/m/ping/sessions/${id}/close`);
		toast('Sitzung abgeschlossen');
		await Promise.all([load(), loadSummary()]);
	}

	async function deleteSession() {
		confirmDelete = false;
		await api.del(`/api/m/ping/sessions/${id}`);
		toast('Sitzung gelöscht');
		await loadSummary();
		await goto('/m/ping');
	}

	async function copyLink() {
		try {
			await navigator.clipboard.writeText(`${location.origin}/m/ping/${id}`);
			toast('Link kopiert');
		} catch {
			toast('Kopieren nicht möglich');
		}
	}

	async function toggle(field: 'sound' | 'notify') {
		if (!s) return;
		let value = !s[field];
		if (field === 'notify' && value) value = await requestNotificationPermission();
		await api.patch(`/api/m/ping/sessions/${id}`, { [field]: value });
		await Promise.all([load(), loadSummary()]);
	}

	const addSkipped = $derived((addPreview?.invalid ?? 0) + (addPreview?.duplicates ?? 0));
	async function addTargets() {
		addError = '';
		try {
			const result = await api.post<{ added: number }>(`/api/m/ping/sessions/${id}/targets`, {
				format: addFormat,
				content: addContent,
				accept_skips: addSkipped > 0
			});
			adding = false;
			addContent = '';
			addPreview = null;
			toast(`${result.added} ${result.added === 1 ? 'Ziel' : 'Ziele'} hinzugefügt`);
			await Promise.all([load(), loadSummary()]);
		} catch (e) {
			addError = e instanceof ApiError ? e.message : 'Fehlgeschlagen';
		}
	}

	function stateText(t: Target): string {
		return { up: 'erreichbar', down: 'nicht erreichbar', pending: 'noch offen' }[t.state];
	}

	function eventText(e: PingEvent): string {
		const words = { up: 'erreichbar', down: 'nicht erreichbar', pending: 'noch offen' };
		if (e.kind === 'state') {
			if (e.old_state === 'pending') return `erster Zustand: ${words[e.new_state ?? 'pending']}`;
			return e.new_state === 'up' ? 'wieder erreichbar' : 'nicht mehr erreichbar';
		}
		if (e.kind === 'baseline') return 'Ausgangslage festgehalten';
		if (e.kind === 'closed') return 'Sitzung abgeschlossen';
		if (e.kind === 'added') return `Ziele hinzugefügt (${e.detail})`;
		return '';
	}

	function gapReason(reason: string): string {
		return reason === 'restart' ? 'netdeck lief nicht' : 'Laptop im Ruhezustand oder netdeck angehalten';
	}

	const menuItems = $derived([
		...(closed ? [] : [{ label: 'Abschliessen…', icon: 'lock', action: () => (confirmClose = true) }]),
		{ label: 'Link kopieren', icon: 'link', action: copyLink },
		{ label: 'Löschen…', icon: 'trash', danger: true, action: () => (confirmDelete = true) }
	]);

	const COLS = '8px minmax(0,1.4fr) 130px 70px minmax(0,0.8fr) 168px 96px';
	const PREP_COLS = '8px minmax(0,1.4fr) 130px 80px minmax(0,1fr) 170px';
</script>

{#snippet crumbs()}
	<a href="/m/ping">Ping-Monitor</a><Icon name="chevron-right" /><b>{s?.name ?? '…'}</b>
{/snippet}

{#snippet nameCell(t: Target)}
	<span class="n" title={t.name || t.address}>{t.name || t.address}{#if t.is_new}<span class="tag">neu</span>{/if}</span>
	<span class="s" title={[t.address, t.method, t.runtime?.resolve_error || t.resolved_ip].filter(Boolean).join('  ')}>{t.address}</span>
	<span class="q">{t.method}</span>
	<span class="q" title={t.runtime?.resolve_error || t.resolved_ip || ''}>
		{#if t.runtime?.resolve_error}<span class="down">{t.runtime.resolve_error}</span>{:else if t.resolved_ip !== t.address}{t.resolved_ip}{/if}
	</span>
{/snippet}

{#snippet groupHeader(key: string, led: string, label: string, count: number, right = '')}
	<button
		type="button"
		class="grp"
		aria-expanded={!collapsed[key]}
		onclick={() => (collapsed[key] = !collapsed[key])}
	>
		<Icon name={collapsed[key] ? 'chevron-right' : 'chevron-down'} /><span class="p {led}"></span>{label}<span
			class="c">{count}</span
		>
		{#if right}<span class="r">{right}</span>{/if}
	</button>
{/snippet}

{#snippet limited(key: string, list: Target[], row: Snippet<[Target]>)}
	{@const all = expanded[key] || list.length <= SHOW_FIRST + 3}
	{#each all ? list : list.slice(0, SHOW_FIRST) as t (t.id)}
		{@render row(t)}
	{/each}
	{#if !all}
		<button type="button" class="morerow" onclick={() => (expanded[key] = true)}>
			{list.length - SHOW_FIRST} weitere anzeigen
		</button>
	{/if}
{/snippet}

{#snippet missingRow(t: Target)}
	<div class="row" style:grid-template-columns={COLS}>
		<span class="p down" title="fehlt"></span>
		{@render nameCell(t)}
		<span class="tr down">weg seit {clock(t.down_since)}</span>
		<span class="tr q">{t.down_since ? duration(secondsBetween(t.down_since, end)) : ''}</span>
	</div>
{/snippet}

{#snippet backRow(t: Target)}
	<div class="row" style:grid-template-columns={COLS}>
		<span class="p up" title="erreichbar"></span>
		{@render nameCell(t)}
		{#if t.back_since}
			<span class="tr">zurück {clock(t.back_since)}</span>
			<span class="tr q">{duration(t.downtime_s)} weg</span>
		{:else}
			<span class="tr q">nie weg</span><span></span>
		{/if}
	</div>
{/snippet}

{#snippet beforeRow(t: Target)}
	<div class="row dim" style:grid-template-columns={COLS}>
		<span class="p off" title="vorher nicht erreichbar"></span>
		{@render nameCell(t)}
		<span class="tr q">{t.state === 'up' ? 'antwortet jetzt' : 'keine Antwort'}</span><span></span>
	</div>
{/snippet}

{#snippet openRow(t: Target)}
	<div class="row" style:grid-template-columns={COLS}>
		<span class="p unk" title="noch offen"></span>
		{@render nameCell(t)}
		<span class="tr q">wird gemessen</span><span></span>
	</div>
{/snippet}

{#snippet prepRow(t: Target)}
	<div class="row" style:grid-template-columns={PREP_COLS}>
		<span class="p" class:up={t.state === 'up'} class:off={t.state === 'down'} class:unk={t.state === 'pending'}></span>
		{@render nameCell(t)}
		<span class="tr q">
			{#if t.state === 'up'}
				antwortet{#if t.runtime?.rtt_ms != null}, {Math.max(1, Math.round(t.runtime.rtt_ms))} ms{/if}
			{:else if t.state === 'down'}
				keine Antwort
			{:else}
				{t.runtime?.misses ?? 0} von 3 ohne Antwort
			{/if}
		</span>
	</div>
{/snippet}

<PageHeader {crumbs} details={!notFound}>
	{#snippet actions()}
		{#if s}
			<Menu items={menuItems} title={closed ? 'Link kopieren, Löschen' : 'Abschliessen, Link kopieren, Löschen'} />
			{#if !closed}
				<button type="button" class="btn out" onclick={() => (adding = true)}><Icon name="plus" />Ziele hinzufügen</button>
			{/if}
			{#if prep}
				<button
					type="button"
					class="btn pri"
					disabled={busy || s.rounds < s.rounds_needed}
					title={s.rounds < s.rounds_needed ? 'Erst nach drei Messrunden möglich' : ''}
					onclick={captureBaseline}>Ausgangslage festhalten</button
				>
			{:else}
				<button type="button" class="btn pri" disabled={busy} onclick={exportProtocol}>
					<Icon name="download" />Protokoll exportieren
				</button>
			{/if}
		{/if}
	{/snippet}
</PageHeader>

{#if notFound}
	<div class="empty">Diese Sitzung gibt es nicht mehr. <a href="/m/ping">Zur Übersicht</a></div>
{:else if detail && s}
	{#if prep}
		<div class="callout">
			<div>
				<div class="t">Halte die Ausgangslage fest, kurz bevor der Umbau beginnt</div>
				<div class="s">
					Danach zeigt netdeck, was fehlt und was wieder da ist. Die Ausgangslage lässt sich nicht
					nachträglich ändern.
				</div>
			</div>
			<span class="rounds" aria-label="{Math.min(s.rounds, s.rounds_needed)} von {s.rounds_needed} Messrunden">
				{#each { length: s.rounds_needed }, i (i)}<i class:done={i < s.rounds}></i>{/each}
				{s.rounds >= s.rounds_needed ? `${s.rounds_needed} Messrunden fertig` : `Messrunde ${s.rounds + 1} von ${s.rounds_needed}`}
			</span>
		</div>
	{/if}
	{#if closed}
		<div class="frozen">
			<Icon name="lock" />Abgeschlossen am {date(s.closed_at)} um {clock(s.closed_at, new Date(s.closed_at ?? ''))}.
			Die Werte zeigen den Stand beim Abschluss und ändern sich nicht mehr.
		</div>
	{/if}
	<div class="tbar">
		{#if prep}
			<span class="lead">Aktueller Zustand aller {detail.counts.targets} Ziele</span>
		{:else}
			<button type="button" class="vt" class:on={tab === 'overview'} onclick={() => setTab('overview')}>Übersicht</button>
			<button type="button" class="vt" class:on={tab === 'targets'} onclick={() => setTab('targets')}>Ziele</button>
			<button type="button" class="vt" class:on={tab === 'events'} onclick={() => setTab('events')}>Ereignisse</button>
		{/if}
		<div class="spacer"></div>
		{#if filtering || query}
			<!-- svelte-ignore a11y_autofocus -->
			<input class="input search" bind:value={query} placeholder="Name, Adresse, Methode" aria-label="Ziele filtern" autofocus />
		{:else}
			<button type="button" class="btn" onclick={() => (filtering = true)}><Icon name="filter" />Filter</button>
		{/if}
	</div>
	<div class="body" class:noprops={!ui.detailsOpen}>
		<!-- svelte-ignore a11y_no_noninteractive_tabindex (scrolls, so the keyboard has to reach it) -->
		<div class="list" role="region" aria-label="Liste" tabindex="0">
			{#if prep}
				{@render groupHeader('prep_down', 'off', 'Antworten nicht', group('prep_down').length, 'werden als «schon vorher nicht erreichbar» festgehalten')}
				{#if !collapsed.prep_down}{@render limited('prep_down', group('prep_down'), prepRow)}{/if}
				{#if group('prep_open').length}
					{@render groupHeader('prep_open', 'unk', 'Noch offen', group('prep_open').length)}
					{#if !collapsed.prep_open}{@render limited('prep_open', group('prep_open'), prepRow)}{/if}
				{/if}
				{@render groupHeader('prep_up', 'up', 'Antworten', group('prep_up').length)}
				{#if !collapsed.prep_up}{@render limited('prep_up', group('prep_up'), prepRow)}{/if}
			{:else if tab === 'overview'}
				{@render groupHeader('missing', 'down', closed ? 'Fehlte beim Abschluss' : 'Fehlt noch', missing.length, 'nach Ausfallbeginn')}
				{#if !collapsed.missing}
					{#each missing as t (t.id)}{@render missingRow(t)}{/each}
					{#if missing.length === 0}
						<div class="none">{closed ? 'Beim Abschluss fehlte nichts.' : 'Alles, was vorher erreichbar war, ist wieder da.'}</div>
					{/if}
					{#each gapsSinceBaseline as g (g.start)}
						<div class="gaprow">
							<span class="p unk"></span>{clock(g.start)} bis {clock(g.end)} nicht gemessen, {gapReason(g.reason)}. Was in dieser Zeit passiert ist, ist unbekannt.
						</div>
					{/each}
				{/if}
				{#if open.length}
					{@render groupHeader('open', 'unk', 'Noch offen', open.length, 'neu, Ausgangslage folgt')}
					{#if !collapsed.open}{#each open as t (t.id)}{@render openRow(t)}{/each}{/if}
				{/if}
				{@render groupHeader('back', 'up', 'Wieder da', back.shown.length + back.fresh.length, 'neueste zuerst')}
				{#if !collapsed.back}
					{#if back.fresh.length}
						<button type="button" class="newrow" onclick={showFresh}>
							{back.fresh.length} {back.fresh.length === 1 ? 'neuer Eintrag' : 'neue Einträge'} anzeigen
						</button>
					{/if}
					{@render limited('back', back.shown, backRow)}
				{/if}
				{@render groupHeader('before', 'off', 'Schon vorher nicht erreichbar', before.length)}
				{#if !collapsed.before}{@render limited('before', before, beforeRow)}{/if}
			{:else if tab === 'targets'}
				<div class="row head full" style:grid-template-columns="8px minmax(0,1.4fr) 130px 80px minmax(0,1fr) 120px 130px 110px">
					<span></span><span>Name</span><span>Adresse</span><span>Methode</span><span>Aufgelöst</span>
					<span>Ausgangslage</span><span>Aktuell</span><span class="tr">Ausfall total</span>
				</div>
				{#each targets as t (t.id)}
					<div class="row full" style:grid-template-columns="8px minmax(0,1.4fr) 130px 80px minmax(0,1fr) 120px 130px 110px">
						<span class="p" class:up={t.state === 'up'} class:down={t.state === 'down' && t.baseline_state === 'up'} class:off={t.state === 'down' && t.baseline_state !== 'up'} class:unk={t.state === 'pending'}></span>
						{@render nameCell(t)}
						<span class="s">{t.baseline_state ? { up: 'erreichbar', down: 'nicht erreichbar', pending: '' }[t.baseline_state] : 'folgt'}</span>
						<span title={t.state_since ? `seit ${dayTime(t.state_since)}` : ''}>{stateText(t)}</span>
						<span class="tr q">{t.baseline_state === 'up' && t.outages ? duration(t.downtime_s) : ''}</span>
					</div>
				{/each}
			{:else}
				{#each filteredEvents.slice(0, eventsLimit) as e (e.id)}
					{#if e.kind === 'gap'}
						<div class="gaprow">
							<span class="p unk"></span>{clock(e.ts)} bis {clock(e.end_ts)} nicht gemessen, {gapReason(e.detail)}.
						</div>
					{:else}
						{@const t = e.target_id ? targetsById.get(e.target_id) : undefined}
						<div class="row ev" style:grid-template-columns="8px 110px minmax(0,1.4fr) 130px minmax(0,1fr)">
							<span class="p" class:up={e.new_state === 'up'} class:down={e.new_state === 'down'} class:info={e.kind !== 'state'}></span>
							<span class="q">{dayTime(e.ts).replace(/^heute /, '')}</span>
							<span class="n">{t ? t.name || t.address : ''}</span>
							<span class="s">{t?.address ?? ''}</span>
							<span class:down={e.new_state === 'down'}>{eventText(e)}</span>
						</div>
					{/if}
				{/each}
				{#if filteredEvents.length > eventsLimit}
					<button type="button" class="morerow" onclick={() => (eventsLimit += EVENTS_STEP)}>
						{filteredEvents.length - eventsLimit} weitere anzeigen
					</button>
				{/if}
			{/if}
		</div>
		{#if ui.detailsOpen}
			<aside class="props" aria-label="Details">
				<div class="pr">
					<span class="k">Status</span>
					<span class="v">
						{#if prep}<span class="ss prep sm"></span>Vorbereitung
						{:else if closed}<span class="ss done"></span>Abgeschlossen
						{:else}<span class="p live"></span>Überwachung läuft{/if}
					</span>
				</div>
				{#if s.customer}<div class="pr"><span class="k">Kunde</span><span class="v">{s.customer}</span></div>{/if}
				<div class="pr">
					<span class="k">Ausgangslage</span>
					{#if s.baseline_at}<span class="v">{closed ? dayTime(s.baseline_at) : clock(s.baseline_at)}</span>
					{:else}<span class="v dim">noch nicht festgehalten</span>{/if}
				</div>
				{#if closed}
					<div class="pr"><span class="k">Abgeschlossen</span><span class="v">{dayTime(s.closed_at)}</span></div>
					<div class="pr">
						<span class="k">Dauer</span>
						<span class="v dim">{duration(secondsBetween(s.baseline_at ?? s.created_at, s.closed_at ?? undefined))}</span>
					</div>
				{:else}
					<div class="pr"><span class="k">Intervall</span><span class="v">{s.interval_s} s, Timeout {s.timeout_ms / 1000} s</span></div>
					{#if prep}
						<div class="pr"><span class="k">Messrunden</span><span class="v">{Math.min(s.rounds, s.rounds_needed)} von {s.rounds_needed}</span></div>
					{:else}
						<div class="pr"><span class="k">Gestartet</span><span class="v dim">{dayTime(s.created_at)}</span></div>
					{/if}
				{/if}
				{#if s.baseline_at && detail.timeline.baseline_up > 0}
					<div class="hr"></div>
					<TrendChart {detail} />
				{/if}
				<div class="hr"></div>
				<div class="pr"><span class="k">Ziele</span><span class="v">{detail.counts.targets}</span></div>
				{#if !prep}
					<div class="pr">
						<span class="k">Lücken</span>
						<span class="v dim">
							{#if detail.counts.gaps}<span class="p unk"></span>{detail.counts.gaps}, total {duration(detail.counts.gap_seconds)}{:else}keine{/if}
						</span>
					</div>
				{/if}
				<div class="hr"></div>
				{#if closed}
					<div class="pr">
						<span class="k">Protokoll</span>
						<span class="v dim">{s.exported_at ? `exportiert ${dayTime(s.exported_at)}` : 'noch nicht exportiert'}</span>
					</div>
				{:else}
					<div class="pr">
						<span class="k">Ton</span>
						<button type="button" class="v toggle" class:dim={!s.sound} aria-pressed={s.sound} onclick={() => toggle('sound')}>
							<Icon name={s.sound ? 'volume' : 'volume-off'} />{s.sound ? 'An' : 'Aus'}
						</button>
					</div>
					<div class="pr">
						<span class="k">Meldungen</span>
						<button type="button" class="v toggle" class:dim={!s.notify} aria-pressed={s.notify} onclick={() => toggle('notify')}>
							<Icon name="bell" />{s.notify ? 'An' : 'Aus'}
						</button>
					</div>
				{/if}
			</aside>
		{/if}
	</div>
{/if}

<Dialog bind:open={confirmClose} title="Sitzung abschliessen?">
	Die Überwachung stoppt. Die Sitzung bleibt lesbar und exportierbar, die Werte ändern sich danach
	nicht mehr.
	{#snippet actions()}
		<button type="button" class="btn out" onclick={() => (confirmClose = false)}>Abbrechen</button>
		<button type="button" class="btn pri" onclick={closeSession}>Abschliessen</button>
	{/snippet}
</Dialog>

<Dialog bind:open={confirmDelete} title="Sitzung löschen?">
	«{s?.name}» mit allen Zielen und Ereignissen wird gelöscht. Exportiere vorher das Protokoll, wenn du es
	noch brauchst.
	{#snippet actions()}
		<button type="button" class="btn out" onclick={() => (confirmDelete = false)}>Abbrechen</button>
		<button type="button" class="btn danger" onclick={deleteSession}>Löschen</button>
	{/snippet}
</Dialog>

<Dialog bind:open={adding} title="Ziele hinzufügen" wide>
	<ImportPanel
		sessionId={id}
		existing={detail?.counts.targets ?? 0}
		bind:format={addFormat}
		bind:content={addContent}
		bind:preview={addPreview}
	/>
	{#snippet actions()}
		<span class="hint addhint" class:down={!!addError}>
			{addError || (s?.baseline_at ? 'Neue Ziele bekommen ihre eigene Ausgangslage und werden als «neu» markiert.' : '')}
		</span>
		<button type="button" class="btn out" onclick={() => (adding = false)}>Abbrechen</button>
		<button type="button" class="btn pri" disabled={!addPreview?.ready} onclick={addTargets}>
			{addPreview?.ready ?? 0} {addPreview?.ready === 1 ? 'Ziel' : 'Ziele'} hinzufügen{addSkipped ? `, ${addSkipped} ${addSkipped === 1 ? 'Zeile' : 'Zeilen'} auslassen` : ''}
		</button>
	{/snippet}
</Dialog>

<style>
	.callout {
		flex: none;
		display: flex;
		align-items: center;
		gap: 16px;
		padding: 14px 20px;
		border-bottom: 1px solid var(--line);
		background: color-mix(in srgb, var(--accent) 7%, var(--surface));
	}
	.callout .t {
		font-weight: 600;
	}
	.callout .s {
		margin-top: 2px;
	}
	.rounds {
		margin-left: auto;
		display: flex;
		align-items: center;
		gap: 6px;
		color: var(--soft);
		white-space: nowrap;
	}
	.rounds i {
		width: 8px;
		height: 8px;
		border-radius: 50%;
		box-shadow: inset 0 0 0 1.5px var(--accent);
	}
	.rounds i.done {
		background: var(--accent);
	}
	.frozen {
		flex: none;
		display: flex;
		align-items: center;
		gap: 10px;
		padding: 10px 20px;
		border-bottom: 1px solid var(--line);
		color: var(--soft);
	}
	.frozen :global(.i) {
		color: var(--soft);
	}
	.tbar .lead {
		color: var(--soft);
		padding-left: 6px;
	}
	.search {
		height: 28px;
		width: 220px;
	}
	.body {
		flex: 1;
		display: grid;
		grid-template-columns: minmax(0, 1fr) 304px;
		min-height: 0;
	}
	.body.noprops {
		grid-template-columns: minmax(0, 1fr);
	}
	.list {
		overflow: auto;
		min-height: 0;
	}
	.row.head {
		height: 30px;
		min-height: 30px;
		color: var(--soft);
		font-size: 12px;
		position: sticky;
		top: 0;
		background: var(--surface);
		z-index: 1;
	}
	.row.dim .n {
		color: var(--soft);
	}
	.none {
		padding: 10px 20px 10px 40px;
		color: var(--soft);
		border-bottom: 1px solid var(--line);
	}
	.props {
		border-left: 1px solid var(--line);
		padding: 16px 18px;
		display: flex;
		flex-direction: column;
		gap: 2px;
		overflow: auto;
	}
	.pr {
		display: grid;
		grid-template-columns: 104px 1fr;
		align-items: center;
		min-height: 30px;
		gap: 8px;
	}
	.k {
		color: var(--soft);
	}
	.v {
		display: flex;
		align-items: center;
		gap: 8px;
		font-weight: 500;
		min-width: 0;
	}
	.v.dim {
		color: var(--soft);
		font-weight: 400;
	}
	.toggle {
		justify-self: start;
		padding: 2px 6px;
		margin-left: -6px;
		border-radius: 6px;
	}
	.toggle:hover {
		background: var(--hover);
	}
	.hr {
		height: 1px;
		background: var(--line);
		margin: 12px 0;
	}
	.addhint {
		margin-right: auto;
		align-self: center;
	}
	.empty a {
		color: var(--accent);
	}
	/* Two lines per device when the list is narrow: half a screen, or the details are open. */
	.list {
		container: list / inline-size;
	}
	/* A laptop with open details: the name comes first, the resolved address goes. */
	@container list (min-width: 661px) and (max-width: 880px) {
		.row:not(.ev) {
			grid-template-columns: 8px minmax(0, 1fr) 118px 62px 160px 88px !important;
			gap: 12px;
		}
		.row.full {
			grid-template-columns: 8px minmax(0, 1fr) 118px 126px 126px 96px !important;
		}
		.row.ev {
			grid-template-columns: 8px 92px minmax(0, 1fr) 118px 172px !important;
			gap: 12px;
		}
		.row:not(.ev) > :nth-child(5),
		.row.full > :nth-child(4) {
			display: none;
		}
	}
	@container list (max-width: 660px) {
		.row.head {
			display: none;
		}
		.row {
			grid-template-columns: 8px minmax(0, 1fr) auto !important;
			gap: 0 12px;
			padding-block: 7px;
		}
		.row > .n {
			grid-column: 2;
		}
		.row:not(.ev) > :nth-child(3) {
			grid-area: 2 / 2;
		}
		/* Method and resolved address: the title of the address has them. */
		.row:not(.ev) > :nth-child(4),
		.row:not(.ev) > :nth-child(5) {
			display: none;
		}
		.row:not(.ev) > :nth-child(6) {
			grid-area: 1 / 3;
		}
		.row:not(.ev) > :nth-child(7) {
			grid-area: 2 / 3;
			text-align: right;
		}
		.row:not(.ev) > :nth-child(8) {
			display: none;
		}
		.ev > :nth-child(2) {
			grid-area: 1 / 3;
		}
		.ev > :nth-child(4) {
			grid-area: 2 / 2;
		}
		.ev > :nth-child(5) {
			grid-area: 2 / 3;
		}
	}
</style>
