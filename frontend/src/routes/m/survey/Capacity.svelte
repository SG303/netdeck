<script lang="ts">
	import { locale, tr } from '#lib/i18n/index.svelte.ts';
	import { serverText } from '#lib/i18n/messages.ts';
	import type { Session } from './session.svelte';
	import type { Metric, Rack } from './model';
	let { session, id, rack }: { session: Session; id: string; rack: Rack } = $props();
	let selected = $state(''), reason = $state(''), value = $state<number | undefined>();
	const number = $derived(new Intl.NumberFormat(locale(), { maximumFractionDigits: 4 }));
	const missing = $derived<Record<string, [string, string]>>({
		ports: [tr.survey.baseDemandOrConnectionsOf, tr.survey.numberOfPortsInThe],
		poe: [tr.survey.wattsPerEndpointOrManual, tr.survey.poeBudgetOfTheSwitches],
		space: [tr.survey.spaceDemandOrHeightOf, tr.survey.rackSizeInU],
		power: [tr.survey.powerDemandOfTheRack, tr.survey.availablePowerInTheRack],
		uplinks: [tr.survey.requiredUplinks, tr.survey.connectionsOrNumberOfUplinks]
	});
	function show(n: number | null) { return n === null ? tr.common.open : number.format(n); }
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

<h3>{tr.survey.capacity}</h3>
<small>{tr.survey.supplyMinusDemandGivesThe}</small>
<div class="resources">
	<div class="line"><span>{tr.survey.resource}</span><span>{tr.survey.supply}</span><span>{tr.survey.demand}</span><span>{tr.survey.remainder}</span></div>
	{#each rack.metrics as m (m.key)}
		{@const unit = serverText(m.unit)}
		<details>
			<summary class="line">
				<span>{serverText(m.title)}{m.unit==='W'||m.unit==='HE'?' · '+unit:''}</span>
				<span>{show(m.available)}</span><strong>{show(m.needed)}{m.reason?' *':''}</strong>
				<span class:down={m.delta!==null&&m.delta<0}>{show(m.delta)}</span>
			</summary>
			<div class="basis">
				<p>{tr.survey.base(serverText(m.source), show(m.base), unit)}{m.key==='ports'&&rack.additional?tr.survey.additional(rack.additional):''}</p>
				{#if ['ports','poe','space'].includes(m.key)}
					<p>{tr.survey.afterGrowthReserve(m.growth, show(m.grown), unit, m.margin)}</p>
				{/if}
				{#if m.base===null}<p>{tr.survey.missingValue(missing[m.key][0])}</p>
				{:else}<p>{tr.survey.calculated(show(m.calculated), unit)}</p>{/if}
				{#if m.available===null}<p>{tr.survey.supplyOpen(missing[m.key][1])}</p>{/if}
				{#if m.reason}<p>{tr.survey.correctedTo(m.needed, unit, m.reason)}</p>{/if}
				{#if m.key==='poe'}
					{#each rack.endpoints as device (device.id)}
						<small>{tr.survey.supplyWInTotal(device.quantity, device.name, show(device.watts))}</small>
					{/each}
				{/if}
				{#if m.key===selected}
					<form onsubmit={e=>{e.preventDefault();save();}}>
						<div class="survey-grid">
							<label>{tr.survey.demand2(unit)}<input type="number" class="input" required min="0" max="10000000" bind:value/></label>
							<label>{tr.survey.reason}<input class="input" maxlength="32000" required bind:value={reason}/></label>
						</div>
						<button class="btn pri" disabled={!reason.trim()}>{tr.common.apply}</button>
						<button type="button" class="btn" onclick={()=>selected=''}>{tr.common.cancel}</button>
						{#if m.reason}<button type="button" class="btn out" onclick={()=>save(true)}>{tr.survey.removeCorrection}</button>{/if}
					</form>
				{:else}<button class="btn out" onclick={()=>edit(m)}>{tr.survey.correctDemand}</button>{/if}
			</div>
		</details>
	{/each}
</div>
{#if rack.failure}
	<p class:down={rack.failure.available < rack.failure.needed}>{tr.survey.poeWithOneFailedPower(show(rack.failure.available), show(rack.failure.needed))}</p>
{/if}
{#each rack.warnings as w (w)}<p>{serverText(w)}</p>{/each}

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
