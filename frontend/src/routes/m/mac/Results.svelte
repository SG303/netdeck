<script lang="ts">
	import { api } from '#lib/api.ts';
	import Dialog from '#lib/components/Dialog.svelte';
	import { errorText, type Plan, type Report, type Review, type Row } from './model';

	let { report, plan, closed, save }: {
		report: Report; plan: Plan; closed: boolean; save: (plan: Plan) => Promise<boolean>;
	} = $props();
	// Stored values, like the statuses below: they stay German, only the display changes.
	const reviewStates = ['Offen', 'In Abklärung', 'Geklärt']; // stays German
	const colors: Record<string,string> = {
		'Korrekt': 'up', 'Vorhanden': 'up', 'Fehlend': 'down', 'Anderes VLAN': 'warn',
		'Anderer Port': 'warn', 'Unklar': 'unk', 'Neu': 'info', 'Nicht mehr gesehen': 'off'
	};
	let query = $state('');
	let picked = $state<string[]>([]);
	let picker = $state<HTMLDetailsElement>();
	const names = $derived([...new Set(plan.switches.map(s => s.name))]);
	// Frozen reports from earlier versions lack the switch list; derive it from the locations.
	function switchesOf(r: Row) {
		if (r.switches) return r.switches;
		const places = [r.old, r.history].flatMap(text => text.split(', '));
		return names.filter(n => places.some(l => l === n || l.startsWith(n + '/') || l.startsWith(n + ' · ')));
	}
	const scoped = $derived.by(() => {
		if (!picked.length) return report.rows;
		const wanted = new Set(picked);
		return report.rows.filter(r => switchesOf(r).some(n => wanted.has(n)));
	});
	const counts = $derived.by(() => {
		const result: Record<string, number> = {};
		for (const r of scoped) result[r.status] = (result[r.status] ?? 0) + 1;
		return result;
	});
	let status = $state('');
	let reviewState = $state('');
	let cumulative = $state(false);
	let offset = $state(0);
	let selected = $state<string[]>([]);
	let editing = $state(false);
	let review = $state<Review>({ state: reviewStates[0], comment: '', note: '' });
	let ping = $state(false);
	let pingName = $state('');
	let targets = $state('');
	let error = $state('');
	let pingId = $state(0);
	const limit = 100;
	const checked = $derived(new Set(selected));
	const chosen = $derived(report.rows.filter(r => checked.has(r.key)));
	const addresses = $derived([...new Set((chosen.length ? chosen : report.rows).flatMap(r => r.ips))]);
	const filtered = $derived.by(() => {
		const text = query.trim().toLowerCase();
		return scoped.filter(r => (!status || r.status === status)
			&& (!reviewState || r.state === reviewState)
			&& (!text || [r.mac,r.vendor,...r.ips,r.old,r.now,r.expected,r.port,r.comment,r.history]
				.some(v => v.toLowerCase().includes(text))));
	});
	const visible = $derived(filtered.slice(offset, offset+limit));
	$effect(() => {
		if (offset > 0 && offset >= filtered.length) offset = 0;
	});

	function edit(row?: Row) {
		if (row) selected = [row.key];
		const previous = selected.length === 1 ? plan.reviews[selected[0]] : null;
		review = previous ? { ...previous } : { state: reviewStates[0], comment: '', note: '' };
		editing = true;
	}

	async function applyReview() {
		const reviews = { ...plan.reviews };
		for (const { key, evidence } of chosen) {
			const old = reviews[key];
			reviews[key] = { evidence, state: review.state,
				comment: selected.length > 1 && !review.comment ? old?.comment ?? '' : review.comment,
				note: selected.length > 1 && !review.note ? old?.note ?? '' : review.note };
		}
		if (await save({ ...plan, reviews })) {
			editing = false;
			selected = [];
			offset = 0;
		}
	}

	async function startPing() {
		try {
			const result = await api.post<{id: number}>('/api/m/ping/sessions', {
				format: 'paste', name: pingName, content: targets, customer: plan.customer
			});
			pingId = result.id;
			ping = false;
		} catch (e) { error = errorText(e); }
	}
</script>

<div class="toolbar spread">
	<h1>Vergleichsergebnisse</h1>
	<div class="toolbar">
		<button class="vt" class:on={!cumulative} onclick={() => cumulative = false}>Aktueller Stand</button>
		<button class="vt" class:on={cumulative} onclick={() => cumulative = true}>Seit Umbau</button>
	</div>
</div>
<p class="s">{cumulative ? 'Mindestens einmal wie erwartet gesehen. Spätere Abweichungen bleiben unter «Aktuell» sichtbar.' : 'Je Switch zählt die letzte Erfassung. Fehlende Einträge belegen keinen Ausfall.'}</p>
{#if report.rows.some(r => r.status === 'Vorhanden')}
	<p class="s">Vorhanden · nur Präsenz geprüft, kein vollständiger VLAN-Abgleich möglich.</p>
{/if}
<div class="toolbar filters">
	<button class="vt" class:on={!status} onclick={() => { status = ''; offset = 0; }}>Alle · {scoped.length}</button>
	{#each Object.entries(colors) as [label,color] (label)}
		{#if counts[label] || status === label}
			<button class="vt" class:on={status === label} onclick={() => { status = label; offset = 0; }}>
				<span class="p {color}"></span>{serverText(label)} · {counts[label] ?? 0}
			</button>
		{/if}
	{/each}
</div>
<div class="toolbar">
	<input class="input" type="search" placeholder="MAC, IP, Hersteller, VLAN, Port …" aria-label="Einträge suchen" bind:value={query} oninput={() => offset = 0} />
	<select class="input" aria-label="Bearbeitungsstand" bind:value={reviewState} onchange={() => offset = 0}>
		<option value="">Alle Bearbeitungsstände</option>
		{#each reviewStates as name (name)}<option value={name}>{serverText(name)}</option>{/each}
	</select>
	{#if names.length > 1}
		<details class="picker" bind:this={picker}>
			<summary class="input">{picked.length ? `Switches · ${picked.length} gewählt` : 'Alle Switches'}</summary>
			<div class="menu" role="group" aria-label="Switches filtern">
				{#each names as name (name)}
					<label><input type="checkbox" value={name} bind:group={picked} onchange={() => offset = 0} /> {name}</label>
				{/each}
				<button class="link" disabled={!picked.length} onclick={() => { picked = []; offset = 0; }}>Alle anzeigen</button>
			</div>
		</details>
	{/if}
	<div class="spacer"></div>
	{#if selected.length}
		<button class="btn" onclick={() => selected = []}>Auswahl aufheben ({selected.length})</button>
		{#if !closed}<button class="btn out" onclick={() => edit()}>Auswahl bearbeiten</button>{/if}
	{/if}
	{#if addresses.length}
		<button class="btn out" onclick={() => {
			targets = addresses.join('\n'); pingName = plan.name; error = ''; ping = true;
		}}>Ping-Sitzung erstellen ({addresses.length})</button>
	{/if}
	{#if pingId}<a href="/m/ping/{pingId}" class="link" target="_blank" rel="noreferrer">Ping-Sitzung öffnen ↗</a>{/if}
</div>
<svelte:window onclick={(e: MouseEvent) => {
	if (picker?.open && !picker.contains(e.target as Node)) picker.open = false;
}} />
<div class="scroller">
	<table>
		<thead><tr>
			<th><input type="checkbox" aria-label="Alle Treffer auswählen" checked={!!filtered.length && filtered.every(r => checked.has(r.key))}
				onchange={e => selected = e.currentTarget.checked ? filtered.map(r => r.key) : []} /></th>
			<th>Aktuell</th><th>MAC-Adresse / IP</th><th>Vorher</th><th>Erwartet</th>
			<th>{cumulative ? 'Alle Orte seit Umbau' : 'Nachher'}</th><th>{cumulative ? 'Wie erwartet gesehen' : 'Zuletzt gesehen'}</th><th>Bearbeitung</th>
		</tr></thead>
		<tbody>
			{#each visible as r (r.key)}
				<tr>
					<td><input type="checkbox" aria-label="Auswählen {r.key}" value={r.key} bind:group={selected} /></td>
					<td><span class="p {colors[r.status]}"></span> {serverText(r.status)}</td>
					<td><b class="mono">{r.mac}</b><span class="muted">{r.vendor}</span>
						{#if r.ips.length > 1}<span class="warnc">Zuordnung prüfen</span>{/if}
						<span class="muted">{r.ips.join(', ')}</span>
					</td>
					<td>{r.old || '–'}<span class="muted">{r.lastBefore}</span></td>
					<td>{r.expected ? 'VLAN ' + r.expected : '–'}<span class="muted">{r.port}</span></td>
					<td>{(cumulative ? r.history : r.now) || '–'}</td>
					<td>{cumulative ? serverText(r.cumulative) : r.last || '–'}
						{#if cumulative && r.first}<span class="muted">Wieder da ab {r.first}</span>{/if}
					</td>
					<td>
						{#if closed}{serverText(r.state)}{:else}<button class="link" onclick={() => edit(r)}>{serverText(r.state) || 'Kommentieren'}</button>{/if}
						<span class="muted">{r.comment}</span>
						{#if r.changed}<span class="warnc">Befund geändert · erneut prüfen</span>{/if}
						{#if plan.reviews[r.key]?.note}<span class="muted">Intern · {plan.reviews[r.key].note}</span>{/if}
					</td>
				</tr>
			{:else}
				<tr><td colspan="8">Keine Treffer</td></tr>
			{/each}
		</tbody>
	</table>
</div>
<div class="toolbar">
	<span class="s">{filtered.length ? offset+1 : 0}–{offset + visible.length} von {filtered.length}</span>
	<button class="btn out" disabled={offset === 0} onclick={() => offset -= limit}>Zurück</button>
	<button class="btn out" disabled={offset + limit >= filtered.length} onclick={() => offset += limit}>Weiter</button>
</div>

<Dialog bind:open={editing} title="Bearbeitung · {selected.length} Einträge">
	{#if selected.length > 1}<p class="s">Leere Texte behalten bestehende Kommentare und Notizen bei.</p>{/if}
	<div class="fields">
		<label>Bearbeitungsstand<select class="input" bind:value={review.state}>
			{#each reviewStates as name (name)}<option value={name}>{serverText(name)}</option>{/each}
		</select></label>
		<label>Protokollkommentar<textarea class="input" bind:value={review.comment} maxlength="500"></textarea></label>
		<label>Interne Notiz<textarea class="input" bind:value={review.note} maxlength="500"></textarea></label>
	</div>
	{#snippet actions()}
		<button class="btn" onclick={() => editing = false}>Abbrechen</button>
		<button class="btn pri" onclick={applyReview}>Übernehmen</button>
	{/snippet}
</Dialog>
<Dialog bind:open={ping} title="Ping-Sitzung erstellen">
	<p class="s">Ziele vor dem Start prüfen. Der Ping-Monitor startet sofort.</p>
	<div class="fields">
		<label>Sitzungsname<input class="input" bind:value={pingName} maxlength="120" /></label>
		<label>IP-Adressen<textarea class="input" bind:value={targets}></textarea></label>
	</div>
	{#if error}<p class="down">{error}</p>{/if}
	{#snippet actions()}
		<button class="btn" onclick={() => ping = false}>Abbrechen</button>
		<button class="btn pri" disabled={!targets.trim() || !pingName.trim()} onclick={startPing}>Überwachung starten</button>
	{/snippet}
</Dialog>

<style>
	.filters { margin: 16px 0 10px; padding: 10px 0; border-block: 1px solid var(--line); }
	.vt { gap: 6px; }
	input[type=search] { width: 245px; }
	.picker { position: relative; }
	.picker summary { display: flex; align-items: center; list-style: none; color: var(--ink); font-weight: 400; }
	.picker summary::after { content: '▾'; margin-left: 8px; color: var(--soft); }
	.menu { position: absolute; z-index: 3; top: calc(100% + 4px); left: 0; min-width: 220px; max-height: 320px; overflow: auto;
		display: grid; gap: 2px; padding: 8px 10px; background: var(--surface); border: 1px solid var(--line-strong); border-radius: 6px; }
	.menu label { padding: 4px 0; white-space: nowrap; }
	.menu .link { margin-top: 6px; }
	textarea.input { height: 84px; padding: 8px; }
	td:first-child { width: 32px; }
	td:nth-child(2) { min-width: 115px; }
	td:nth-child(n+4) { min-width: 105px; max-width: 250px; }
</style>
