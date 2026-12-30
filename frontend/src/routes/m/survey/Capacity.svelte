<script lang="ts">
	import type { Session } from './session.svelte';
	import type { Metric, Rack } from './model';
	let { session, id, rack }: { session: Session; id: string; rack: Rack } = $props();
	let selected = $state(''), reason = $state(''), value = $state<number | undefined>();
	const number = $derived(new Intl.NumberFormat(locale(), { maximumFractionDigits: 4 }));
	const missing = $derived<Record<string, [string, string]>>({
		ports: ['Basisbedarf oder Anschlüsse der Endgeräte', 'Portzahl im Rack oder an den Switches'],
		poe: ['Watt je Endgerät oder manueller PoE-Bedarf', 'PoE-Budget der Switches oder des Racks'],
		space: ['Platzbedarf oder Höhe aller Geräte in HE', 'Rackgrösse in HE'],
		power: ['Strombedarf des Racks oder aller Geräte', 'verfügbare Leistung im Rack'],
		uplinks: ['benötigte Uplinks', 'Verbindungen oder Anzahl Uplinks der Switches']
	});
	function show(n: number | null) { return n === null ? 'Offen' : number.format(n); }
	function edit(m: Metric) {
		selected = m.key;
		value = m.needed ?? undefined;
		reason = m.reason;
	}
	function save(clear = false) {
		const objects = { ...session.data.objects }, item = objects[id];
		const corrections = { ...item.details.corrections };
		if (clear) delete corrections[selected];
		else if (value != null && reason.trim()) corrections[selected] = { value, reason: reason.trim() };
		else return;
		objects[id] = { ...item, details: { ...item.details, corrections } };
		session.edit({ objects });
		selected = '';
	}
</script>

<h3>Kapazitäten</h3>
<small>Bestand abzüglich Bedarf ergibt den Rest. Zeile öffnen für Berechnungsweg und Korrektur.</small>
<div class="resources">
	<div class="line"><span>Ressource</span><span>Bestand</span><span>Bedarf</span><span>Rest</span></div>
	{#each rack.metrics as m (m.key)}
		<details>
			<summary class="line">
				<span>{m.title}{m.unit==='W'||m.unit==='HE'?' · '+m.unit:''}</span>
				<span>{show(m.available)}</span><strong>{show(m.needed)}{m.reason?' *':''}</strong>
				<span class:down={m.delta!==null&&m.delta<0}>{show(m.delta)}</span>
			</summary>
			<div class="basis">
				<p>{m.source} · Basis {show(m.base)} {m.unit}{m.key==='ports'&&rack.additional?' (inkl. '+rack.additional+' zusätzliche)':''}</p>
				{#if ['ports','poe','space'].includes(m.key)}
					<p>Nach {m.growth} % Wachstum · {show(m.grown)} {m.unit} &nbsp; + {m.margin} % Reserve</p>
				{/if}
				{#if m.base===null}<p>Fehlende Angabe · {missing[m.key][0]}</p>
				{:else}<p>Berechnet · {show(m.calculated)} {m.unit}</p>{/if}
				{#if m.available===null}<p>Bestand offen · {missing[m.key][1]}</p>{/if}
				{#if m.reason}<p>* Korrigiert auf {m.needed} {m.unit} · {m.reason}</p>{/if}
				{#if m.key==='poe'}
					{#each rack.endpoints as device (device.id)}
						<small>Bestand · {device.quantity} × {device.name} · total {show(device.watts)} W</small>
					{/each}
				{/if}
				{#if m.key===selected}
					<form onsubmit={e=>{e.preventDefault();save();}}>
						<div class="survey-grid">
							<label>Bedarf ({m.unit})<input type="number" class="input" required min="0" max="10000000" bind:value/></label>
							<label>Begründung<input class="input" maxlength="32000" required bind:value={reason}/></label>
						</div>
						<button class="btn pri" disabled={!reason.trim()}>Übernehmen</button>
						<button type="button" class="btn" onclick={()=>selected=''}>Abbrechen</button>
						{#if m.reason}<button type="button" class="btn out" onclick={()=>save(true)}>Korrektur aufheben</button>{/if}
					</form>
				{:else}<button class="btn out" onclick={()=>edit(m)}>Bedarf korrigieren</button>{/if}
			</div>
		</details>
	{/each}
</div>
{#if rack.failure}
	<p class:down={rack.failure.available < rack.failure.needed}>PoE bei Ausfall eines Netzteils · {show(rack.failure.available)} W verbleiben für {show(rack.failure.needed)} W Bedarf.</p>
{/if}
{#each rack.warnings as w (w)}<p>{w}</p>{/each}

<style>
	.resources { margin-top:12px; overflow:auto; font-variant-numeric:tabular-nums }
	.line { display:grid; grid-template-columns:minmax(145px,1.6fr) repeat(3,minmax(66px,1fr)); text-align:right; gap:6px; padding:9px 12px; border-bottom:1px solid var(--line) }
	.line span:first-child { text-align:left }
	div.line { font-size:12px; color:var(--soft) }
	summary { cursor:pointer }
	summary:hover,.basis { background:var(--hover) }
	summary span:first-child::before { content:'›'; display:inline-block; margin-right:9px; color:var(--accent) }
	details[open] summary span:first-child::before { transform:rotate(90deg) }
	.basis { padding:9px 16px; overflow-wrap:anywhere }
</style>
