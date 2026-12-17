<script lang="ts">
	import { onMount } from 'svelte';
	import { api } from '#lib/api.ts';
	import { base, errorText, toggle, type Saved, type Summary, type Library } from './model';
	import { merged, type Catalog } from './editor';
	import { choices, emptySelection, groups, withDependencies, type Reuse, type Group } from './reuse';
	let { customer, selection = $bindable(), loading = $bindable() }: { customer: string; selection: Reuse | undefined; loading: boolean } = $props();
	let projects = $state.raw<Summary[]>([]), source = $state.raw<Saved>(), target = $state.raw<Library>();
	let id = $state(''), error = $state(''), pick = $state(emptySelection());
	const sourceName = $derived(projects.find(x => String(x.id) === id)?.customer);
	const options = $derived(source && target ? choices(source, target) : null);
	const included = $derived(source ? withDependencies(source.data, $state.snapshot(pick)) : emptySelection());
	const count = $derived(Object.values(included).reduce((n, ids) => n + ids.length, 0));
	$effect(() => {
		selection = source && id ? { source: Number(id), revision: source.revision, generation: source.generation, ...included } : undefined;
	});
	onMount(() => { void api.get<Summary[]>(base + '/projects').then(items => projects = items).catch(e => error = errorText(e)); });
	async function load(key: string) {
		id = key; error = ''; source = undefined; pick = emptySelection();
		if (!id) { loading = false; return; }
		loading = true;
		try {
			const [previous, config] = await Promise.all([api.get<Saved>(base + '/projects/' + key + '?edit=true'), api.get<Catalog>(base + '/library')]);
			if (id !== key) return;
			if (previous.data.fields.review_import) throw Error('Bitte zuerst die Übernahme im Quellprojekt bestätigen.');
			target = merged(config.standard, config.personal);
			source = previous;
		} catch (e) { if (id === key) error = errorText(e); }
		finally { if (id === key) loading = false; }
	}
</script>
{#if projects.length}
 <label>Aus früherer Aufnahme übernehmen<select class="input" value={id} onchange={e=>void load(e.currentTarget.value)}>
 <option value="">Ohne Übernahme starten</option>
 {#each projects as p (p.id)}<option value={String(p.id)}>{p.customer} · {p.name}</option>{/each}
 </select></label>
{/if}
{#if error}<p role="alert" class="down">{error}</p>{/if}
{#if source&&options}
 <div>
 {#if customer.trim()&&customer.trim()!==sourceName}<p class="survey-alert">Anderer Kunde · Prüfe die ausgewählten Angaben und Bilder besonders sorgfältig.</p>{/if}
 <p>{count} Einträge ausgewählt. Benötigte Standorte, übergeordnete Objekte und Verbindungsenden werden automatisch ergänzt.</p>
 <small>Notizen, interne Kommentare, Korrekturen, Kontakte und Pendenzen bleiben im Quellprojekt. Fotos sind wieder intern.</small>
 {#each Object.entries(options) as [k,items] (k)}
 {@const group=k as Group}
 {#if items.length}
 <details>
 <summary>{groups[group]} · {included[group].length} / {items.length}</summary>
 <div class="survey-line">
 <button type="button" class="btn out" onclick={()=>pick[group]=items.filter(x=>!x.invalid).map(x=>x.id)}>Alle auswählen</button>
 <button type="button" class="btn" onclick={()=>pick[group]=[]}>Auswahl leeren</button>
 </div>
 {#each items as v (v.id)}
 {@const auto=included[group].includes(v.id)&&!pick[group].includes(v.id)}
 <label class="survey-choice">
 <input type="checkbox" checked={included[group].includes(v.id)} disabled={auto||v.invalid} onchange={()=>pick[group]=toggle(pick[group],v.id)}/>
 {#if group==='photos'}<img loading="lazy" src={base+'/projects/'+id+'/photos/'+v.id} alt={v.title}/>{/if}
 <span>{v.title}<small>{v.invalid?'Nicht mehr kompatibel':v.info}{auto?' · automatisch ergänzt':''}</small></span>
 </label>
 {/each}
 </details>
 {/if}
 {/each}
 </div>
{/if}
<style>
 summary{cursor:pointer;padding:11px 0;border-bottom:1px solid var(--line)}
 .survey-line{padding:8px 0}
 img{width:76px;height:60px;object-fit:contain}
 span{overflow-wrap:anywhere}
</style>
