<script lang="ts">
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { untrack } from 'svelte';
	import Dialog from '#lib/components/Dialog.svelte';
	import { api } from '#lib/api.ts';
	import { base, errorText } from './model';
	import type { Session } from './session.svelte';

	let { session, open = $bindable() }: { session: Session; open: boolean } = $props();
	const plan = $state(untrack(() => structuredClone(session.data.fields.plan)));
	const reserves = $derived({ ports: tr.survey.ports, poe: tr.survey.poe, space: tr.survey.rackSpace });
	let remember = $state(false), busy = $state(false), error = $state('');
	async function save(e: SubmitEvent) {
		e.preventDefault();
		busy = true;
		try {
			const current = $state.snapshot(plan);
			if (remember) await api.put(base + '/margins', current.margins);
			session.fields({ plan: current });
			open = false;
		} catch (e) { error = errorText(e); }
		finally { busy = false; }
	}
</script>

<Dialog bind:open title={tr.survey.planningBasis} wide>
	<form class="survey survey-dialog" id="survey-plan" onsubmit={save}>
		<h3>{tr.survey.growthAndTechnicalReserve}</h3>
		<p>{tr.survey.theReserveAppliesToThe}</p>
		<div class="survey-grid">
			<label>{tr.survey.growth2}<input class="input" type="number" min="0" max="1000" step="0.01" required bind:value={plan.growth}/></label>
			{#each Object.entries(reserves) as [key,title] (key)}
				<label>{tr.survey.reserve(title)}<input class="input" type="number" min="0" max="1000" step="0.01" required bind:value={plan.margins[key as keyof typeof reserves]}/></label>
			{/each}
		</div>
		<label><input type="checkbox" bind:checked={remember}/> {tr.survey.useTheseThreeReservesFor}</label>
		<h3>{tr.survey.quantityBasis}</h3>
		<p>{tr.survey.exactlyOneSourceCountsPer}</p>
		{#each ['population','managed'] as key (key)}
			{@const source=key==='managed'?'managed':'population'}
			<div class="survey-grid">
				<label>{source==='managed'?tr.survey.managedDevices:tr.survey.nacEndpoints}<select class="input" bind:value={plan[source]}>
					<option value="inventory">{tr.survey.deviceInventory}</option><option value="answers">{tr.survey.interviewSiteTables}</option><option value="manual">{tr.survey.manual}</option>
				</select></label>
				{#if plan[source]==='manual'}
					<label>{tr.survey.quantity}<input class="input" type="number" min="0" max="10000000" required bind:value={plan[source==='managed'?'managed_count':'nac_count']}/></label>
				{/if}
			</div>
		{/each}
		<div class="survey-grid">
			<label>{tr.survey.licenceModel}<select class="input" bind:value={plan.license_model}>
				<option value="unknown">{tr.common.open}</option><option value="endpoint">{tr.survey.byNacEndpoints}</option><option value="managed">{tr.survey.byManagedDevices}</option>
			</select></label>
			{#if plan.license_model!=='unknown'}
				<label>{tr.survey.devicesPerLicence}<input class="input" type="number" min="1" max="1000000" required bind:value={plan.per_license}/></label>
			{/if}
		</div>
		{#if error}<p role="alert">{error}</p>{/if}
	</form>
	{#snippet actions()}
		<button class="btn" onclick={()=>open=false}>{tr.common.cancel}</button>
		<button class="btn pri" form="survey-plan" type="submit" disabled={busy}>{tr.common.save}</button>
	{/snippet}
</Dialog>
