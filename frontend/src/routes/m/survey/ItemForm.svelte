<script lang="ts">
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { untrack } from 'svelte';
	import Dialog from '#lib/components/Dialog.svelte';
	import { kinds, label, type Item, type Data } from './model';
	import { actions as decisions, blank, canContain, equipment, parent, supplies } from './inventory';

	let { open = $bindable(), initial, data, save }: { open: boolean; initial: Item; data: Data; save: (value: Item) => void } = $props();
	const item = $state(untrack(() => structuredClone(initial)));
	const kind = untrack(() => item.kind);
	const d = item.details;
	const device = equipment.includes(kind);
	let under = $state(untrack(() => parent(initial)));
	const choices = $derived(Object.entries(data.objects).filter(([, o]) => o.site === item.site && canContain(o.kind, kind)));
	const strategies = $derived({ '': tr.common.automatic, inventory: tr.survey.deviceInventory, profile: tr.survey.endpointProfiles, like: tr.survey.asBefore, patched: tr.survey.patchedOutlets, used: tr.survey.measuredUse, outlets: tr.survey.allOutlets, manual: tr.survey.manual });
	const issue = $derived.by(() => {
		if (!item.name.trim()) return tr.survey.theLabelIsMissing;
		if (item.quantity > 1 && d.serial) return tr.survey.enterSerialNumbersForSingle;
		if (kind === 'switch' && d.ports != null && Number(d.used) > Number(d.ports)) return tr.survey.morePortsUsedThanAvailable;
		if (kind === 'link') {
			if (d.a && d.a === d.b) return tr.survey.pleaseChooseDifferentEndpoints;
			if (Number(d.used ?? 0) + Number(d.reserved ?? 0) > Number(d.fibers ?? item.quantity)) return tr.survey.usedAndReservedCapacityExceeds;
		}
		return '';
	});
	function submit(e: SubmitEvent) {
		e.preventDefault();
		if (issue) return;
		const { rack, parent } = blank(item.site, kind, under, data.objects);
		save({ ...$state.snapshot(item), name: item.name.trim(), rack, parent });
		open = false;
	}
	function field(key: string, fallback = '') {
		const value = d[key];
		return typeof value === 'object' ? fallback : String(value ?? fallback);
	}
	function set(key: string, value: string | number | boolean) {
		if (value === '') delete d[key]; else d[key] = value;
	}
</script>

{#snippet text(key:string,name:string)}
	<label>{name}<input class="input" maxlength="32000" value={field(key)} oninput={e=>set(key,e.currentTarget.value)}/></label>
{/snippet}
{#snippet num(key:string,name:string,step=1,max=10000000,min=0)}
	<label>{name}<input class="input" type="number" {min} {max} {step} value={Number(d[key]??NaN)}
		oninput={e=>set(key,e.currentTarget.value===''?'':e.currentTarget.valueAsNumber)}/></label>
{/snippet}
{#snippet select(key:string,name:string,options:Record<string,string>,fallback='')}
	<label>{name}<select class="input" value={field(key,fallback)} onchange={e=>set(key,e.currentTarget.value)}>
		{#each Object.entries(options) as [id,title] (id)}<option value={id}>{title}</option>{/each}
	</select></label>
{/snippet}
{#snippet flag(key:string,name:string,hint:string)}
	<label>{name}<select class="input" value={field(key)} onchange={e=>set(key,e.currentTarget.value===''?'':e.currentTarget.value==='true')}>
		<option value="">{hint}</option><option value="true">{tr.survey.yes}</option><option value="false">{tr.survey.no}</option>
	</select></label>
{/snippet}

<Dialog bind:open wide title={kinds[kind]+' · '+data.sites[item.site]}>
	<form class="survey survey-dialog" id="survey-object" onsubmit={submit}>
		<div class="survey-grid">
			<label>{tr.survey.label}<input class="input" required maxlength="180" bind:value={item.name}/></label>
			<label>{tr.survey.assignment}<select class="input" bind:value={under}>
				<option value={item.site}>{data.sites[item.site]}</option>
				{#each choices as [id,o] (id)}<option value={id}>{kinds[o.kind]} · {o.name}</option>{/each}
			</select></label>
			{#if device||kind==='link'}
				<label>{tr.survey.quantity}<input class="input" type="number" required min="1" max="1000000" bind:value={item.quantity}/></label>
				{@render select('action',tr.survey.plannedAction,decisions,'open')}
			{/if}
		</div>
		{#if device}
			<h3>{tr.survey.deviceData}</h3>
			<small>{tr.survey.detailsPerDeviceWithSeveral}</small>
			<div class="survey-grid">
				{@render text('manufacturer',tr.survey.vendor)}{@render text('model',tr.survey.model)}
				{#if item.quantity===1||d.serial}{@render text('serial',tr.survey.serialNumber)}{/if}
				{@render text('software',tr.survey.softwareVersion)}{@render num('year',tr.survey.yearOfInstallation,1,2200,1900)}
				{@render text('lifecycle',tr.survey.lifecycle)}{@render text('speed',tr.survey.speed)}
			</div>
			{#if kind==='switch'}
				<h3>{tr.survey.accessAndUplinks}</h3>
				<div class="survey-grid">
					{@render num('ports',tr.survey.accessPorts2)}{@render num('used',tr.survey.portsUsed)}
					{@render num('budget',tr.survey.poeBudgetW,0.01)}{@render num('load',tr.survey.poeLoadW,0.01)}
					{@render num('uplinks',tr.survey.uplinks)}{@render text('optics',tr.survey.transceiver)}{@render text('stack',tr.survey.stackCluster)}
				</div>
			{:else}
				<h3>{tr.survey.connectionDemand}</h3>
				<small>{tr.survey.anApCountsAsOne}</small>
				<div class="survey-grid">
					{@render num('connections',tr.survey.physicalPorts)}{@render text('shared',tr.survey.sharedPortGroup)}{@render num('poe',tr.survey.poeDemandW,0.01)}
				</div>
			{/if}
			<h3>{tr.survey.rackPowerAndManagement}</h3>
			<div class="survey-grid">
				{@render num('position',tr.survey.rackPosition)}{@render num('height',tr.survey.heightU)}{@render text('psu',tr.survey.powerSupplies)}
				{@render num('watts',tr.survey.powerDemandW,0.01)}
				{@render flag('managed',tr.survey.managed,kind==='device'?tr.common.open:tr.survey.defaultYes)}{@render flag('nac',tr.survey.nacEndpoint,tr.common.open)}
			</div>
		{:else if kind==='rack'}
			<h3>{tr.survey.accessPorts2}</h3>
			<small>{tr.survey.automaticTakesTheValueFrom}</small>
			<div class="survey-grid">
				{@render select('strategy',tr.survey.sizing,strategies)}
				{#if !['profile','inventory'].includes(String(d.strategy))}{@render num('demand',tr.survey.baseDemandForPorts)}{/if}
				{@render num('additional',tr.survey.additionalPorts)}{@render num('capacity',tr.survey.portsAvailable)}
				{@render select('evidence',tr.survey.evidence,{'':tr.survey.fromTheInterview,estimate:tr.survey.estimate,snapshot:tr.survey.snapshot,measured:tr.survey.measurement,document:tr.survey.documentation})}
			</div>
			<h3>{tr.survey.supplyAndSpace}</h3>
			<div class="survey-grid">
				{@render select('poe_source',tr.survey.poeBasis,{inventory:tr.survey.deviceInventory,profile:tr.survey.endpointProfiles,manual:tr.survey.manual},'inventory')}
				{#if d.poe_source==='manual'}{@render num('poe_demand',tr.survey.poeDemandW,0.01)}{/if}
				{@render num('budget',tr.survey.poeAvailableW,0.01)}{@render num('units',tr.survey.rackSizeU)}{@render num('space',tr.survey.spaceDemandU)}
				{@render num('power',tr.survey.powerAvailableW,0.01)}{@render num('power_demand',tr.survey.powerDemandW,0.01)}{@render num('required_uplinks',tr.survey.uplinksRequired)}
			</div>
			<h3>{tr.survey.deviationsFromTheProject}</h3>
			<div class="survey-grid">
				{@render num('growth',tr.survey.growth2,0.01,1000)}{@render num('port_margin',tr.survey.reservePorts,0.01,1000)}
				{@render num('poe_margin',tr.survey.reservePoe,0.01,1000)}{@render num('space_margin',tr.survey.reserveSpace,0.01,1000)}
			</div>
		{:else if kind==='link'}
			<small>{tr.survey.enterTheQuantityForParallel}</small>
			{#each ['a','b'] as end (end)}
				<div class="survey-grid">
					<label>{tr.survey.end(end.toUpperCase())}<select class="input" value={field(end)} onchange={e=>set(end,e.currentTarget.value)}>
						<option value="">{tr.common.open}</option>
						{#each Object.entries(data.objects).filter(([,o])=>o.kind!=='link') as [id] (id)}
							<option value={id}>{label(data,id)}</option>
						{/each}
					</select></label>
					{@render text('port_'+end,tr.survey.port+end.toUpperCase())}{@render text('connector_'+end,tr.survey.connector+end.toUpperCase())}
					{@render text('optic_'+end,tr.survey.optic+end.toUpperCase())}
				</div>
			{/each}
			<div class="survey-grid">
				{@render text('media',tr.survey.categoryFibreType)}{@render num('fibers',tr.survey.fibresInTotal)}{@render num('used',tr.survey.used2)}{@render num('reserved',tr.survey.reserved2)}
				{@render num('length',tr.survey.lengthM,0.01)}{@render text('speed',tr.survey.speed)}{@render text('redundant',tr.survey.redundancyGroup2)}{@render text('path',tr.survey.physicalCableRoute)}
				{@render select('report',tr.survey.measurementReport,{open:tr.common.open,yes:tr.survey.available2,no:tr.survey.missing},'open')}
				{@render select('supply',tr.survey.supplyOfOptics,supplies,'open')}{@render text('condition',tr.survey.condition)}
				{@render flag('uplink',tr.survey.countAsUplink,tr.survey.defaultYes)}
			</div>
		{:else if kind==='interface'}
			<div class="survey-grid">{@render text('speed',tr.survey.speed)}{@render text('media',tr.survey.medium)}{@render text('optics',tr.survey.optic2)}</div>
		{/if}
		<label>{tr.common.internalNotes}<textarea class="input" rows="2" maxlength="32000" value={String(d.notes??'')} oninput={e=>set('notes',e.currentTarget.value)}></textarea></label>
	</form>
	{#snippet actions()}
		{#if issue}<span class="hint">{issue}</span>{/if}
		<button class="btn" onclick={()=>open=false}>{tr.common.cancel}</button>
		<button class="btn pri" type="submit" form="survey-object" disabled={!!issue}>{tr.common.save}</button>
	{/snippet}
</Dialog>
