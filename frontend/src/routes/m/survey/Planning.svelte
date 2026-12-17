<script lang="ts">
	import { untrack } from 'svelte';
	import Dialog from '#lib/components/Dialog.svelte';
	import { api } from '#lib/api.ts';
	import { base, errorText } from './model';
	import type { Session } from './session.svelte';

	let { session, open = $bindable() }: { session: Session; open: boolean } = $props();
	const plan = $state(untrack(() => structuredClone(session.data.fields.plan)));
	const reserves = { ports: 'Ports', poe: 'PoE', space: 'Rackplatz' };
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

<Dialog bind:open title="Planungsgrundlagen" wide>
	<form class="survey survey-dialog" id="survey-plan" onsubmit={save}>
		<h3>Wachstum und technische Reserve</h3>
		<p>Die Reserve gilt für den Bedarf nach Wachstum. Erst das Endergebnis wird aufgerundet. Bereits eingerechnetes Wachstum hier mit 0 % angeben. Eigene Werte im Rack haben Vorrang.</p>
		<div class="survey-grid">
			<label>Wachstum (%)<input class="input" type="number" min="0" max="1000" step="0.01" required bind:value={plan.growth}/></label>
			{#each Object.entries(reserves) as [key,title] (key)}
				<label>Reserve {title} (%)<input class="input" type="number" min="0" max="1000" step="0.01" required bind:value={plan.margins[key as keyof typeof reserves]}/></label>
			{/each}
		</div>
		<label><input type="checkbox" bind:checked={remember}/> Die drei Reserven auch für neue Projekte verwenden</label>
		<h3>Mengenbasis</h3>
		<p>Je Menge zählt genau eine Quelle. Gemeinsam erfasste Standortantworten zählen einmal. Bei Lücken bleibt das Ergebnis offen.</p>
		{#each ['population','managed'] as key (key)}
			{@const source=key==='managed'?'managed':'population'}
			<div class="survey-grid">
				<label>{source==='managed'?'Verwaltete Geräte':'NAC-Endgeräte'}<select class="input" bind:value={plan[source]}>
					<option value="inventory">Gerätebestand</option><option value="answers">Gespräch · Standorttabellen</option><option value="manual">Manuell</option>
				</select></label>
				{#if plan[source]==='manual'}
					<label>Anzahl<input class="input" type="number" min="0" max="10000000" required bind:value={plan[source==='managed'?'managed_count':'nac_count']}/></label>
				{/if}
			</div>
		{/each}
		<div class="survey-grid">
			<label>Lizenzmodell<select class="input" bind:value={plan.license_model}>
				<option value="unknown">Offen</option><option value="endpoint">Nach NAC-Endgeräten</option><option value="managed">Nach verwalteten Geräten</option>
			</select></label>
			{#if plan.license_model!=='unknown'}
				<label>Geräte pro Lizenz<input class="input" type="number" min="1" max="1000000" required bind:value={plan.per_license}/></label>
			{/if}
		</div>
		{#if error}<p role="alert">{error}</p>{/if}
	</form>
	{#snippet actions()}
		<button class="btn" onclick={()=>open=false}>Abbrechen</button>
		<button class="btn pri" form="survey-plan" type="submit" disabled={busy}>Speichern</button>
	{/snippet}
</Dialog>
