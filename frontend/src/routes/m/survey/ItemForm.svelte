<script lang="ts">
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
	const strategies = { '': 'Automatisch', inventory: 'Gerätebestand', profile: 'Endgeräteprofile', like: 'Wie bisher', patched: 'Gepatchte Dosen', used: 'Gemessene Nutzung', outlets: 'Alle Dosen', manual: 'Manuell' };
	const issue = $derived.by(() => {
		if (!item.name.trim()) return 'Bezeichnung fehlt.';
		if (item.quantity > 1 && d.serial) return 'Seriennummern nur bei Einzelgeräten erfassen.';
		if (kind === 'switch' && d.ports != null && Number(d.used) > Number(d.ports)) return 'Mehr belegte Ports als vorhanden.';
		if (kind === 'link') {
			if (d.a && d.a === d.b) return 'Bitte unterschiedliche Endpunkte wählen.';
			if (Number(d.used ?? 0) + Number(d.reserved ?? 0) > Number(d.fibers ?? item.quantity)) return 'Belegte und reservierte Kapazität übersteigt den Bestand.';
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
		<option value="">{hint}</option><option value="true">Ja</option><option value="false">Nein</option>
	</select></label>
{/snippet}

<Dialog bind:open wide title={kinds[kind]+' · '+data.sites[item.site]}>
	<form class="survey survey-dialog" id="survey-object" onsubmit={submit}>
		<div class="survey-grid">
			<label>Bezeichnung<input class="input" required maxlength="180" bind:value={item.name}/></label>
			<label>Zuordnung<select class="input" bind:value={under}>
				<option value={item.site}>{data.sites[item.site]}</option>
				{#each choices as [id,o] (id)}<option value={id}>{kinds[o.kind]} · {o.name}</option>{/each}
			</select></label>
			{#if device||kind==='link'}
				<label>Anzahl<input class="input" type="number" required min="1" max="1000000" bind:value={item.quantity}/></label>
				{@render select('action','Vorgehen',decisions,'open')}
			{/if}
		</div>
		{#if device}
			<h3>Gerätedaten</h3>
			<small>Angaben pro Gerät. Bei mehreren gleichen Geräten wird mit der Anzahl multipliziert.</small>
			<div class="survey-grid">
				{@render text('manufacturer','Hersteller')}{@render text('model','Modell')}
				{#if item.quantity===1||d.serial}{@render text('serial','Seriennummer')}{/if}
				{@render text('software','Softwareversion')}{@render num('year','Installationsjahr',1,2200,1900)}
				{@render text('lifecycle','Lifecycle')}{@render text('speed','Geschwindigkeit')}
			</div>
			{#if kind==='switch'}
				<h3>Access und Uplinks</h3>
				<div class="survey-grid">
					{@render num('ports','Access-Ports')}{@render num('used','Ports belegt')}
					{@render num('budget','PoE-Budget (W)',0.01)}{@render num('load','PoE-Last (W)',0.01)}
					{@render num('uplinks','Uplinks')}{@render text('optics','Transceiver')}{@render text('stack','Stack / Cluster')}
				</div>
			{:else}
				<h3>Anschlussbedarf</h3>
				<small>Bei APs zählt standardmässig ein Port. Bei derselben Portgruppe zählt die höchste Portzahl einmal. Ohne PoE bitte 0 W eintragen.</small>
				<div class="survey-grid">
					{@render num('connections','Physische Ports')}{@render text('shared','Gemeinsame Portgruppe')}{@render num('poe','PoE-Bedarf (W)',0.01)}
				</div>
			{/if}
			<h3>Rack, Strom und Verwaltung</h3>
			<div class="survey-grid">
				{@render num('position','Rackposition')}{@render num('height','Höhe (HE)')}{@render text('psu','Netzteile')}
				{@render num('watts','Strombedarf (W)',0.01)}
				{@render flag('managed','Verwaltet',kind==='device'?'Offen':'Standard · Ja')}{@render flag('nac','NAC-Endgerät','Offen')}
			</div>
		{:else if kind==='rack'}
			<h3>Access-Ports</h3>
			<small>Automatisch übernimmt die Vorgabe aus dem Gespräch oder verwendet die manuelle Basis. Nur zusätzliche, noch nicht gezählte Anschlüsse ergänzen.</small>
			<div class="survey-grid">
				{@render select('strategy','Bemessung',strategies)}
				{#if !['profile','inventory'].includes(String(d.strategy))}{@render num('demand','Basisbedarf Ports')}{/if}
				{@render num('additional','Zusätzliche Ports')}{@render num('capacity','Ports vorhanden')}
				{@render select('evidence','Beleg',{'':'Aus Gespräch',estimate:'Schätzung',snapshot:'Momentaufnahme',measured:'Messung',document:'Dokumentation'})}
			</div>
			<h3>Versorgung und Platz</h3>
			<div class="survey-grid">
				{@render select('poe_source','PoE-Basis',{inventory:'Gerätebestand',profile:'Endgeräteprofile',manual:'Manuell'},'inventory')}
				{#if d.poe_source==='manual'}{@render num('poe_demand','PoE-Bedarf (W)',0.01)}{/if}
				{@render num('budget','PoE vorhanden (W)',0.01)}{@render num('units','Rackgrösse (HE)')}{@render num('space','Platzbedarf (HE)')}
				{@render num('power','Strom verfügbar (W)',0.01)}{@render num('power_demand','Strombedarf (W)',0.01)}{@render num('required_uplinks','Uplinks benötigt')}
			</div>
			<h3>Abweichungen vom Projekt</h3>
			<div class="survey-grid">
				{@render num('growth','Wachstum (%)',0.01,1000)}{@render num('port_margin','Reserve Ports (%)',0.01,1000)}
				{@render num('poe_margin','Reserve PoE (%)',0.01,1000)}{@render num('space_margin','Reserve Platz (%)',0.01,1000)}
			</div>
		{:else if kind==='link'}
			<small>Für parallele Verbindungen die Anzahl angeben. Bei Verbindungen ohne Optik ein Minuszeichen eintragen.</small>
			{#each ['a','b'] as end (end)}
				<div class="survey-grid">
					<label>Ende {end.toUpperCase()}<select class="input" value={field(end)} onchange={e=>set(end,e.currentTarget.value)}>
						<option value="">Offen</option>
						{#each Object.entries(data.objects).filter(([,o])=>o.kind!=='link') as [id] (id)}
							<option value={id}>{label(data,id)}</option>
						{/each}
					</select></label>
					{@render text('port_'+end,'Port '+end.toUpperCase())}{@render text('connector_'+end,'Stecker '+end.toUpperCase())}
					{@render text('optic_'+end,'Optik '+end.toUpperCase())}
				</div>
			{/each}
			<div class="survey-grid">
				{@render text('media','Kategorie / Fasertyp')}{@render num('fibers','Fasern gesamt')}{@render num('used','Belegt')}{@render num('reserved','Reserviert')}
				{@render num('length','Länge (m)',0.01)}{@render text('speed','Geschwindigkeit')}{@render text('redundant','Redundanzgruppe')}{@render text('path','Physische Trasse')}
				{@render select('report','Messprotokoll',{open:'Offen',yes:'Vorhanden',no:'Fehlt'},'open')}
				{@render select('supply','Bereitstellung Optiken',supplies,'open')}{@render text('condition','Zustand')}
				{@render flag('uplink','Als Uplink zählen','Standard · Ja')}
			</div>
		{:else if kind==='interface'}
			<div class="survey-grid">{@render text('speed','Geschwindigkeit')}{@render text('media','Medium')}{@render text('optics','Optik')}</div>
		{/if}
		<label>Interne Notizen<textarea class="input" rows="2" maxlength="32000" value={String(d.notes??'')} oninput={e=>set('notes',e.currentTarget.value)}></textarea></label>
	</form>
	{#snippet actions()}
		{#if issue}<span class="hint">{issue}</span>{/if}
		<button class="btn" onclick={()=>open=false}>Abbrechen</button>
		<button class="btn pri" type="submit" form="survey-object" disabled={!!issue}>Speichern</button>
	{/snippet}
</Dialog>
