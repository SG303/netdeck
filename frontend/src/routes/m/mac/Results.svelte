<script lang="ts">
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { serverText } from '#lib/i18n/messages.ts';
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
	<h1>{tr.mac.comparisonResults}</h1>
	<div class="toolbar">
		<button class="vt" class:on={!cumulative} onclick={() => cumulative = false}>{tr.mac.currentState}</button>
		<button class="vt" class:on={cumulative} onclick={() => cumulative = true}>{tr.mac.sinceMigrationStart}</button>
	</div>
</div>
<p class="s">{cumulative ? tr.mac.seenAsExpectedAtLeast : tr.mac.theLatestCaptureOfEach}</p>
{#if report.rows.some(r => r.status === 'Vorhanden')}
	<p class="s">{tr.mac.presentOnlyPresenceCheckedNo}</p>
{/if}
<div class="toolbar filters">
	<button class="vt" class:on={!status} onclick={() => { status = ''; offset = 0; }}>{tr.common.all2(scoped.length)}</button>
	{#each Object.entries(colors) as [label,color] (label)}
		{#if counts[label] || status === label}
			<button class="vt" class:on={status === label} onclick={() => { status = label; offset = 0; }}>
				<span class="p {color}"></span>{serverText(label)} · {counts[label] ?? 0}
			</button>
		{/if}
	{/each}
</div>
<div class="toolbar">
	<input class="input" type="search" placeholder={tr.mac.macIpVendorVlanPort} aria-label={tr.mac.searchEntries} bind:value={query} oninput={() => offset = 0} />
	<select class="input" aria-label={tr.common.reviewStatus} bind:value={reviewState} onchange={() => offset = 0}>
		<option value="">{tr.mac.anyReviewStatus}</option>
		{#each reviewStates as name (name)}<option value={name}>{serverText(name)}</option>{/each}
	</select>
	{#if names.length > 1}
		<details class="picker" bind:this={picker}>
			<summary class="input">{picked.length ? tr.mac.switchesSelected(picked.length) : tr.mac.allSwitches}</summary>
			<div class="menu" role="group" aria-label={tr.mac.filterSwitches}>
				{#each names as name (name)}
					<label><input type="checkbox" value={name} bind:group={picked} onchange={() => offset = 0} /> {name}</label>
				{/each}
				<button class="link" disabled={!picked.length} onclick={() => { picked = []; offset = 0; }}>{tr.mac.showAll}</button>
			</div>
		</details>
	{/if}
	<div class="spacer"></div>
	{#if selected.length}
		<button class="btn" onclick={() => selected = []}>{tr.mac.clearSelection(selected.length)}</button>
		{#if !closed}<button class="btn out" onclick={() => edit()}>{tr.mac.editSelection}</button>{/if}
	{/if}
	{#if addresses.length}
		<button class="btn out" onclick={() => {
			targets = addresses.join('\n'); pingName = plan.name; error = ''; ping = true;
		}}>{tr.mac.createPingSession(addresses.length)}</button>
	{/if}
	{#if pingId}<a href="/m/ping/{pingId}" class="link" target="_blank" rel="noreferrer">{tr.mac.openPingSession}</a>{/if}
</div>
<svelte:window onclick={(e: MouseEvent) => {
	if (picker?.open && !picker.contains(e.target as Node)) picker.open = false;
}} />
<div class="scroller">
	<table>
		<thead><tr>
			<th><input type="checkbox" aria-label={tr.mac.selectAllMatches} checked={!!filtered.length && filtered.every(r => checked.has(r.key))}
				onchange={e => selected = e.currentTarget.checked ? filtered.map(r => r.key) : []} /></th>
			<th>{tr.common.current}</th><th>{tr.mac.macAddressIp}</th><th>{tr.mac.before}</th><th>{tr.mac.expected}</th>
			<th>{cumulative ? tr.mac.allPlacesSinceMigrationStart : tr.mac.after}</th><th>{cumulative ? tr.mac.seenAsExpected : tr.mac.lastSeen}</th><th>{tr.mac.review}</th>
		</tr></thead>
		<tbody>
			{#each visible as r (r.key)}
				<tr>
					<td><input type="checkbox" aria-label={tr.mac.select(r.key)} value={r.key} bind:group={selected} /></td>
					<td><span class="p {colors[r.status]}"></span> {serverText(r.status)}</td>
					<td><b class="mono">{r.mac}</b><span class="muted">{r.vendor}</span>
						{#if r.ips.length > 1}<span class="warnc">{tr.mac.checkTheAssignment}</span>{/if}
						<span class="muted">{r.ips.join(', ')}</span>
					</td>
					<td>{r.old || '–'}<span class="muted">{r.lastBefore}</span></td>
					<td>{r.expected ? 'VLAN ' + r.expected : '–'}<span class="muted">{r.port}</span></td>
					<td>{(cumulative ? r.history : r.now) || '–'}</td>
					<td>{cumulative ? serverText(r.cumulative) : r.last || '–'}
						{#if cumulative && r.first}<span class="muted">{tr.mac.backSince(r.first)}</span>{/if}
					</td>
					<td>
						{#if closed}{serverText(r.state)}{:else}<button class="link" onclick={() => edit(r)}>{serverText(r.state) || tr.mac.comment}</button>{/if}
						<span class="muted">{r.comment}</span>
						{#if r.changed}<span class="warnc">{tr.mac.findingChangedCheckAgain}</span>{/if}
						{#if plan.reviews[r.key]?.note}<span class="muted">{tr.mac.internal(plan.reviews[r.key].note)}</span>{/if}
					</td>
				</tr>
			{:else}
				<tr><td colspan="8">{tr.common.noMatches}</td></tr>
			{/each}
		</tbody>
	</table>
</div>
<div class="toolbar">
	<span class="s">{tr.mac.of(filtered.length ? offset+1 : 0, offset + visible.length, filtered.length)}</span>
	<button class="btn out" disabled={offset === 0} onclick={() => offset -= limit}>{tr.common.back}</button>
	<button class="btn out" disabled={offset + limit >= filtered.length} onclick={() => offset += limit}>{tr.mac.next}</button>
</div>

<Dialog bind:open={editing} title={tr.mac.reviewEntries(selected.length)}>
	{#if selected.length > 1}<p class="s">{tr.mac.emptyTextsKeepExistingComments}</p>{/if}
	<div class="fields">
		<label>{tr.common.reviewStatus}<select class="input" bind:value={review.state}>
			{#each reviewStates as name (name)}<option value={name}>{serverText(name)}</option>{/each}
		</select></label>
		<label>{tr.mac.commentForTheReport}<textarea class="input" bind:value={review.comment} maxlength="500"></textarea></label>
		<label>{tr.mac.internalNote}<textarea class="input" bind:value={review.note} maxlength="500"></textarea></label>
	</div>
	{#snippet actions()}
		<button class="btn" onclick={() => editing = false}>{tr.common.cancel}</button>
		<button class="btn pri" onclick={applyReview}>{tr.common.apply}</button>
	{/snippet}
</Dialog>
<Dialog bind:open={ping} title={tr.mac.createPingSession2}>
	<p class="s">{tr.mac.checkTheTargetsBeforeThe}</p>
	<div class="fields">
		<label>{tr.mac.sessionName}<input class="input" bind:value={pingName} maxlength="120" /></label>
		<label>{tr.mac.ipAddresses}<textarea class="input" bind:value={targets}></textarea></label>
	</div>
	{#if error}<p class="down">{error}</p>{/if}
	{#snippet actions()}
		<button class="btn" onclick={() => ping = false}>{tr.common.cancel}</button>
		<button class="btn pri" disabled={!targets.trim() || !pingName.trim()} onclick={startPing}>{tr.mac.startMonitoring}</button>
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
