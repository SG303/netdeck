<script lang="ts">
	import { goto } from '$app/navigation';
	import { onMount, tick } from 'svelte';
	import { api, download } from '#lib/api.ts';
	import { ask, type Question } from '#lib/ask.svelte.ts';
	import Dialog from '#lib/components/Dialog.svelte';
	import ReportBrand from '#lib/components/ReportBrand.svelte';
	import { dayTime, plural } from '#lib/format.ts';
	import { toast } from '#lib/toast.svelte.ts';
	import { base, emptyPlan, errorText, formats, latest, states, type Brand, type Capture,
		type Device, type Plan, type Report, type Saved } from './model';
	import Import from './Import.svelte';
	import Mappings from './Mappings.svelte';
	import Print from './Print.svelte';
	import Results from './Results.svelte';

	let { mode }: { mode: string } = $props();
	const quick = $derived(mode === 'quick');
	let plan = $state.raw<Plan>(emptyPlan());
	let report = $state.raw<Report | null>(null);
	let draft = $state<Plan>(emptyPlan());
	let revision = $state(0);
	let status = $state<Saved['status']>('prep');
	const closed = $derived(status === 'closed');
	let before = $state<Capture | null>(null);
	let after = $state<Capture | null>(null);
	/** The switch being captured: an existing one by index or a new Nachher switch. */
	let target = $state<{ index: number | null; device: Device; replaces: number | null } | null>(null);
	let capturing = $state(false);
	let viewing = $state<number | null>(null);
	let viewOpen = $state(false);
	let rawShown = $state<number | null>(null);
	let staged = $state(false);
	let capture = $state<Capture | null>(null);
	let switchName = $state('');
	let stage = $state('1');
	let replacement = $state(false);
	let peer = $state('');
	let error = $state('');
	let loading = $state(true);
	let busy = $state(false);
	let editing = $state(false);
	let inputs = $state(true);
	let reset = $state(0);
	let appendix = $state(true);
	let tables = $state.raw<Record<string,string[][]> | null>(null);
	const stages = $derived([...new Set(plan.switches.map(s => s.stage))]);
	// Stages only matter once a migration is split into more than one.
	const showStages = $derived(staged || stages.length > 1);
	const peers = $derived.by(() => {
		if (!target) return [];
		const { name, after } = target.device;
		return plan.switches.filter(s => s.name !== name && s.after === after)
			.flatMap(s => latest(s) ?? []);
	});
	const viewed = $derived(viewing === null ? null : plan.switches[viewing]);

	/** Name of the Nachher switch that continues a Vorher switch. */
	function successor(sw: Device) {
		return sw.peer || sw.name;
	}

	function loaded(value: Saved) {
		plan = value.plan;
		report = value.report;
		revision = value.revision;
		status = value.status;
	}

	onMount(() => {
		async function load() {
			try {
				if (quick || mode === 'new') {
					const brand = await api.get<Brand>('/api/brand');
					plan = { ...plan, brand, ...(quick ? { name: 'Schnellvergleich' } : {}) };
					if (!quick) edit();
				} else loaded(await api.get<Saved>(base + '/plans/' + mode));
			} catch (e) { error = errorText(e); }
			finally { loading = false; }
		}
		void load();
	});

	function edit() {
		draft = {
			...emptyPlan(),
			name: quick ? '' : plan.name,
			customer: plan.customer,
			day: plan.day,
			notes: plan.notes,
			brand: { ...plan.brand },
			vlans: { ...plan.vlans },
			ports: { ...plan.ports }
		};
		editing = true;
	}

	const endpoint = $derived(`${base}/plans/${mode}?revision=${revision}`);
	async function save(value: Plan, action: 'save' | 'close' | 'create' | 'reopen' = 'save') {
		if (busy) return false;
		busy = true;
		error = '';
		try {
			if (action === 'create') {
				const saved = await api.post<Saved>(base + '/plans', value);
				await goto('/m/mac?plan=' + saved.id);
			} else if (quick) {
				report = await api.post<Report>(base + '/compare', value);
				plan = value;
				inputs = false;
			} else if (action === 'reopen') {
				loaded(await api.post<Saved>(`${base}/plans/${mode}/reopen?revision=${revision}`));
			} else {
				loaded(await api.put<Saved>(endpoint + (action === 'close' ? '&close=true&confirm=true' : ''), value));
				toast('Migration gespeichert');
			}
			editing = false;
			target = null;
			capture = null;
			return true;
		} catch (e) {
			error = errorText(e);
			return false;
		} finally { busy = false; }
	}

	function timed(source: Capture) {
		return { ...source, time: source.time || new Date().toISOString() };
	}

	async function compare() {
		if (!before || !after) return;
		const switches = [before,after].map((c,i) => ({
			name: i ? 'Nachher' : 'Vorher', after: !!i, stage: '1', peer: '', captures: [timed(c)]
		}));
		await save({ ...plan, active: ['1'], switches });
	}

	function clear() {
		plan = { ...emptyPlan(), name: 'Schnellvergleich', brand: plan.brand };
		report = null;
		before = after = null;
		draft = emptyPlan();
		error = '';
		inputs = true;
		reset++;
	}

	async function addDevice() {
		const device: Device = {name: switchName.trim(), after: replacement,
			stage: showStages ? stage.trim() : stages[0] ?? '1',
			peer: replacement ? '' : peer, captures: []};
		if (await save({ ...plan, switches: [...plan.switches, device] })) {
			switchName = peer = '';
		}
	}

	function startCapture(index: number | null, device: Device, replaces: number | null = null) {
		error = '';
		capture = null;
		target = { index, device, replaces };
		capturing = true;
	}

	async function record() {
		if (!capture || !target) return;
		const { index, device, replaces } = target;
		const captures = [...device.captures];
		if (replaces !== null) captures[replaces] = { ...captures[replaces], discarded: true };
		captures.push(timed(capture));
		const switches = [...plan.switches];
		if (index === null) switches.push({ ...device, captures });
		else switches[index] = { ...device, captures };
		// The first Nachher capture of a stage starts its evaluation.
		const first = device.after && !plan.switches.some(s => s.after && s.stage === device.stage && s.captures.length);
		const active = first && !plan.active.includes(device.stage) ? [...plan.active, device.stage] : plan.active;
		await save({ ...plan, switches, active });
	}

	function discard(index: number, position: number, discarded: boolean) {
		const switches = [...plan.switches];
		const captures = [...switches[index].captures];
		captures[position] = { ...captures[position], discarded };
		switches[index] = { ...switches[index], captures };
		void save({ ...plan, switches });
	}

	/** The answer only counts for the plan the question was about; the page goes on meanwhile. */
	async function confirmed(question: Question) {
		const shown = plan;
		if (!(await ask(question))) return false;
		if (plan === shown && !busy) return true;
		error = 'Die Migration wurde inzwischen geändert. Bitte nochmals prüfen.';
		return false;
	}

	async function remove(sw: Device) {
		const text = `${sw.name} hat noch keine Erfassungen.`;
		if (await confirmed({ title: 'Switch entfernen?', text, action: 'Entfernen', danger: true })) {
			void save({ ...plan, switches: plan.switches.filter((s) => s !== sw) });
		}
	}

	async function reopen() {
		const text = 'Der eingefrorene Stand wird verworfen und neu ausgewertet.';
		if (await confirmed({ title: 'Migration wieder öffnen?', text, action: 'Wieder öffnen' })) void save(plan, 'reopen');
	}

	async function close() {
		const text = `${plural(report?.unresolved ?? 0, 'ungeklärter Eintrag', 'ungeklärte Einträge')}, ${plural(report?.warnings.length ?? 0, 'Hinweis', 'Hinweise')}. Der Stand wird eingefroren.`;
		if (await confirmed({ title: 'Migration abschliessen?', text, action: 'Abschliessen' })) void save(plan, 'close');
	}

	function toggleStage(stage: string) {
		const active = plan.active.includes(stage) ? plan.active.filter(s => s !== stage) : [...plan.active, stage];
		void save({ ...plan, active });
	}

	/** Customer reports stay German, also the names the quick comparison gives its two switches. */
	function forReport(value: Plan): Plan {
		if (!quick) return value;
		const german = (after: boolean) => after ? 'Nachher' : 'Vorher'; // stays German
		const port = (place: string) => {
			const sw = value.switches.find(s => place.startsWith(s.name + '/'));
			return sw ? german(sw.after) + place.slice(sw.name.length) : place;
		};
		return {
			...value,
			name: 'Schnellvergleich', // stays German
			switches: value.switches.map(s => ({ ...s, name: german(s.after) })),
			ports: Object.fromEntries(Object.entries(value.ports).map(([from, to]) => [port(from), port(to)]))
		};
	}

	async function exportReport(print: boolean) {
		const path = base + '/export?' + (quick ? '' : `id=${mode}&revision=${revision}&`);
		error = '';
		busy = true;
		try {
			if (!print) await download(path, 'netdeck-mac.xlsx', forReport(plan));
			else {
				tables = await api.post<Record<string,string[][]>>(path + 'print_view=true&appendix=' + appendix, forReport(plan));
				await tick();
				await document.querySelector<HTMLImageElement>('.mac-print img')?.decode();
				window.addEventListener('afterprint', () => tables = null, { once: true });
				window.print();
			}
		} catch (e) { error = errorText(e); }
		finally { busy = false; }
	}
</script>

{#if error}<div class="failure" role="alert">{error}</div>{/if}
{#if loading}
	<div class="empty">Wird geladen …</div>
{:else if quick || revision || mode === 'new'}
	<div class="work">
		{#if quick}
			<div class="toolbar spread">
				<h1>Schnellvergleich</h1>
				<div class="toolbar">
					<button class="btn out" disabled={busy} onclick={clear}>Zurücksetzen</button>
					{#if report && !inputs}
						<button class="btn out" onclick={() => inputs = true}>Eingaben ändern</button>
						<button class="btn pri" onclick={edit}>Als Migration speichern</button>
					{/if}
				</div>
			</div>
			<p class="s">Beide Seiten einfügen und prüfen. Ohne Speichern werden die Eingaben beim Verlassen verworfen.</p>
			<div hidden={!inputs}>
				{#key reset}
					<div class="pair">
						<Import label="Vorher" bind:result={before} />
						<Import label="Nachher" bind:result={after} />
					</div>
				{/key}
				<details class="block">
					<summary>VLAN- und Portzuordnungen</summary>
					<Mappings
						bind:ports={() => plan.ports, (v) => (plan = { ...plan, ports: v })}
						bind:vlans={() => plan.vlans, (v) => (plan = { ...plan, vlans: v })}
					/>
				</details>
				<div class="toolbar">
					<span class="s">Statische Einträge auf Client-Ports zählen mit, auch bei NAC.</span>
					<div class="spacer"></div>
					<button class="btn pri" disabled={!before || !after || busy} onclick={compare}>Vergleichen</button>
				</div>
			</div>
		{:else if mode === 'new'}
			<button class="btn pri" onclick={edit}>Neue Migration</button>
		{:else}
			<div class="toolbar spread">
				<h1>{plan.name}</h1>
				<div class="toolbar">
					<span class="ss {closed ? 'done' : status === 'active' ? 'run' : 'prep'}"></span>{states[status]}
					{#if closed}
						<button class="btn out" disabled={busy} onclick={() => void reopen()}>Wieder öffnen</button>
					{:else}
						<button class="btn out" onclick={edit}>Projekt und Zuordnungen</button>
						<button class="btn out" disabled={busy || !report?.rows.length} onclick={() => void close()}>Abschliessen</button>
					{/if}
				</div>
			</div>
			<p class="s">{[plan.customer,plan.day,plan.brand.technician].filter(Boolean).join(' · ')}</p>
			{#if plan.notes}<p class="s">Intern · {plan.notes}</p>{/if}
			<section class="block">
				<div class="toolbar spread">
					<h2>Switches · {plan.switches.length}</h2>
					{#if !closed}
						<div class="toolbar">
							{#if stages.length > 1}
								{#each stages as s (s)}
									<button class="btn out" disabled={busy} onclick={() => toggleStage(s)}>
										Etappe {s} {plan.active.includes(s) ? 'zurückstellen' : 'auswerten'}
									</button>
								{/each}
							{:else if stages.length && !plan.active.length && plan.switches.some(s => s.after && s.captures.length)}
								<button class="btn out" disabled={busy} onclick={() => toggleStage(stages[0])}>Auswerten</button>
							{/if}
						</div>
					{/if}
				</div>
				{#if showStages}
					<p class="s">Etappen teilen den Umbau in Schritte, zum Beispiel pro Stockwerk oder Nacht.
						Eine Etappe zählt im Vergleich, sobald ihr erster Nachher-Switch erfasst ist. Spätere Etappen bleiben bis dahin ausstehend.</p>
				{/if}
				{#if !closed}
					<form class="toolbar" onsubmit={e => { e.preventDefault(); void addDevice(); }}>
						<input class="input" aria-label="Switch-Name" placeholder="Switch oder Stack" maxlength="120" bind:value={switchName} />
						<select class="input" aria-label="Seite" bind:value={replacement}>
							<option value={false}>Vorher</option><option value={true}>Nachher</option>
						</select>
						{#if showStages}
							<label>Etappe <input class="input short" maxlength="120" bind:value={stage} /></label>
						{/if}
						{#if !replacement}
							<input class="input" aria-label="Zugeordneter Switch" placeholder="Neuer Switch (optional)" bind:value={peer} maxlength="120" />
						{/if}
						<button class="btn pri" disabled={busy || (showStages && !stage.trim()) || !switchName.trim()}>Switch hinzufügen</button>
						{#if stages.length < 2}
							<label class="s"><input type="checkbox" bind:checked={staged} /> In Etappen umbauen</label>
						{/if}
					</form>
				{/if}
				{#if plan.switches.length}
					<div class="scroller">
						<table class="fit">
							<thead><tr><th>Switch</th><th>Seite</th>{#if showStages}<th>Etappe</th>{/if}<th>Erfassungen</th><th>Letzte Erfassung</th><th></th></tr></thead>
							<tbody>
								{#each plan.switches as sw,i (i)}
									{@const counted = sw.captures.filter(c => !c.discarded)}
									{@const last = counted.map(c => c.time).sort().at(-1)}
									{@const next = successor(sw)}
									<tr><td><b>{sw.name}</b> {sw.peer ? '→ ' + sw.peer : ''}</td>
										<td>{sw.after ? 'Nachher' : 'Vorher'}</td>
										{#if showStages}<td>{sw.stage} · {plan.active.includes(sw.stage) ? 'aktiv' : 'ausstehend'}</td>{/if}
										<td>{#if sw.captures.length}
											<button class="link" onclick={() => { rawShown = null; viewing = i; viewOpen = true; }}>
												{counted.length} anzeigen{sw.captures.length > counted.length ? ` · ${sw.captures.length - counted.length} verworfen` : ''}
											</button>
										{:else}0{/if}</td>
										<td>{last ? dayTime(last) : 'Ausstehend'}</td>
										<td class="tr actions">{#if !closed}
											<button class="link" onclick={() => startCapture(i, sw)}>MAC-Adressen erfassen</button>
											{#if !sw.after && !plan.switches.some(s => s.after && s.name === next)}
												<button class="link" onclick={() => startCapture(null, {
													name: next, after: true, stage: sw.stage, peer: '', captures: []
												})}>Vergleich MAC-Adressen erfassen</button>
											{/if}
											{#if !sw.captures.length}
												<button class="link" disabled={busy} onclick={() => void remove(sw)}>Entfernen</button>
											{/if}
										{/if}</td>
									</tr>
								{/each}
							</tbody>
						</table>
					</div>
				{:else}
					<p class="s">Lege zuerst die bisherigen Switches an und erfasse pro Switch die Ausgangslage.</p>
				{/if}
			</section>
		{/if}

		{#if report && (!quick || !inputs)}
			{#each report.warnings as warning,i (i)}<p class="notice">{warning}</p>{/each}
			{#if report.history.length}
				<details class="block">
					<summary>Erfassungsverlauf · {report.history.length} Erfassungen</summary>
					{#each report.history as c,i (i)}
						<p class:gone={c.discarded}>{c.time} · {c.name} ({c.after ? 'Nachher' : 'Vorher'}) · {formats[c.format]} · {c.count} Einträge ·
							{c.skipped} ausgelassen {c.status === 'partial' ? '· Unvollständig' : ''} {c.excluded ? '· Ohne ' + c.excluded : ''}
							{#if c.current}<span class="tag">Aktuell</span>{/if}
							{#if c.discarded}<span class="tag">Verworfen</span>{/if}
						</p>
					{/each}
				</details>
			{/if}
			{#if report.rows.length}
				<div class="toolbar block">
					<b>{report.unresolved} ungeklärt</b>
					<div class="spacer"></div>
					<label><input type="checkbox" bind:checked={appendix} /> PDF mit technischem Anhang</label>
					<button class="btn out" disabled={busy} onclick={() => exportReport(true)}>PDF drucken</button>
					<button class="btn pri" disabled={busy} onclick={() => exportReport(false)}>Excel exportieren</button>
				</div>
				<Results {report} {plan} {closed} {save} />
			{/if}
		{/if}
	</div>
{/if}

<Dialog bind:open={editing} wide title={revision ? 'Projekt und Zuordnungen' : 'Neue Migration'}>
	<div class="scroll-form">
		<div class="fields">
			<label>Projektname<input class="input" bind:value={draft.name} maxlength="120" /></label>
			<label>Kunde<input class="input" bind:value={draft.customer} maxlength="500" /></label>
			<label>Datum<input type="date" class="input" bind:value={draft.day} /></label>
			<label>Interne Notizen<input class="input" bind:value={draft.notes} maxlength="500" /></label>
		</div>
		<div class="block">
			<h2>Berichtsvorlage · optional</h2>
			<ReportBrand bind:brand={draft.brand} />
		</div>
		<Mappings bind:vlans={draft.vlans} bind:ports={draft.ports} />
		{#if error}<p class="down">{error}</p>{/if}
	</div>
	{#snippet actions()}
		<button class="btn" onclick={() => editing = false}>Abbrechen</button>
		<button class="btn pri" disabled={busy || !draft.name.trim() || !draft.day} onclick={() => save({
			...plan,
			...$state.snapshot(draft),
			switches: plan.switches,
			active: plan.active,
			reviews: plan.reviews
		}, revision ? 'save' : 'create')}>Migration speichern</button>
	{/snippet}
</Dialog>
{#if target && capturing}
	{@const sw = target.device}
	{@const replaced = target.replaces === null ? undefined : sw.captures[target.replaces]}
	<Dialog bind:open={capturing} wide title="{replaced ? 'Erfassung korrigieren' : 'MAC-Adressen erfassen'} · {sw.name}">
		<div class="scroll-form">
			{#if replaced}
				<p class="s">Die Korrektur wird als neue Erfassung gespeichert. Die bisherige bleibt verworfen im Verlauf.</p>
			{:else if target.index === null}
				<p class="s">Legt {sw.name} als Nachher-Switch an.</p>
			{/if}
			<Import label={sw.after ? 'Nachher' : 'Vorher'} previous={replaced ?? latest(sw)} initial={replaced} {peers} bind:result={capture} />
			{#if error}<p class="down">{error}</p>{/if}
		</div>
		{#snippet actions()}
			<button class="btn" onclick={() => capturing = false}>Abbrechen</button>
			<button class="btn pri" disabled={!capture || busy} onclick={record}>Daten speichern</button>
		{/snippet}
	</Dialog>
{/if}
{#if viewed && viewing !== null}
	{@const index = viewing}
	<Dialog bind:open={viewOpen} wide title="Erfassungen · {viewed.name} ({viewed.after ? 'Nachher' : 'Vorher'})">
		<div class="scroll-form">
			<p class="s">Verworfene Erfassungen zählen nicht mehr, bleiben aber im Verlauf. Zum Korrigieren eine Erfassung als Vorlage für eine neue verwenden.</p>
			<ol class="captures">
				{#each viewed.captures.map((c, j) => ({ c, j })).reverse() as { c, j } (j)}
					{@const info = report?.history.find(h => h.switch === index && h.capture === j)}
					<li class:gone={c.discarded}>
						<div class="toolbar spread">
							<div>
								<b>{dayTime(c.time)}</b>
								{#if c.discarded}<span class="tag">Verworfen</span>{:else if c === latest(viewed)}<span class="tag">Aktuell</span>{/if}
								<span class="muted">{formats[info?.format ?? c.format]}{info ? ` · ${info.count} Einträge · ${info.skipped} ausgelassen` : ''}{c.excluded.length ? ' · Ohne ' + c.excluded.join(', ') : ''}</span>
							</div>
							<div class="toolbar">
								<button class="link" onclick={() => rawShown = rawShown === j ? null : j}>{rawShown === j ? 'Rohdaten ausblenden' : 'Rohdaten anzeigen'}</button>
								{#if !closed}
									{#if !c.discarded}
										<button class="link" onclick={() => { viewOpen = false; startCapture(index, viewed, j); }}>Korrigieren</button>
									{/if}
									<button class="link" disabled={busy} onclick={() => discard(index, j, !c.discarded)}>{c.discarded ? 'Wiederherstellen' : 'Verwerfen'}</button>
								{/if}
							</div>
						</div>
						{#if rawShown === j}
							<pre class="raw">{c.raw.length > 200_000 ? c.raw.slice(0, 200_000) + '\n… gekürzt' : c.raw}</pre>
							{#if c.arp}<p class="s">ARP</p><pre class="raw">{c.arp}</pre>{/if}
							{#if c.lldp}<p class="s">LLDP</p><pre class="raw">{c.lldp}</pre>{/if}
						{/if}
					</li>
				{/each}
			</ol>
			{#if error}<p class="down">{error}</p>{/if}
		</div>
		{#snippet actions()}
			<button class="btn" onclick={() => viewOpen = false}>Schliessen</button>
		{/snippet}
	</Dialog>
{/if}
{#if tables}<Print {tables} logo={plan.brand.logo} />{/if}

<style>
	.short { width: 85px; }
	form { margin-top: 14px; }
	.actions .link { text-align: right; margin-left: 12px; }
	.gone { color: var(--soft); }
	.gone b { text-decoration: line-through; }
	.captures { list-style: none; padding: 0; margin: 12px 0 0; }
	.captures li { padding: 10px 0; border-top: 1px solid var(--line); }
	.raw { max-height: 260px; overflow: auto; margin: 8px 0 0; padding: 8px 10px; background: var(--surface-2); font: 12px/1.6 var(--font); white-space: pre; }
</style>
