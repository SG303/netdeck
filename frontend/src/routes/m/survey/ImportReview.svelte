<script lang="ts">
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { api } from '#lib/api.ts';
	import { base, errorText, type Saved } from './model';
	import { choices, groups, type Group } from './reuse';
	let { id, initial }: { id: string; initial: Saved } = $props();
	const options = $derived(choices(initial));
	let error = $state(''), busy = $state(false);
	async function confirm() {
		busy = true;
		try {
			await api.patch(base + '/projects/' + id, { generation: initial.generation, revision: initial.revision, fields: { review_import: false } });
			window.location.reload();
		} catch (e) { error = errorText(e); busy = false; }
	}
</script>
<div class="page survey"><div class="wrap">
 <a class="btn out" href="/m/survey">{tr.survey.toTheProjectList}</a>
 <h1>{tr.survey.checkWhatWasCopied}</h1>
 <p><b>{initial.data.fields.customer} · {initial.data.fields.name}</b></p>
 <p>{tr.survey.checkTheCopiedInventoryBefore}</p>
 {#each Object.entries(options) as [k,items] (k)}
 {#if items.length}
 <h2>{groups[k as Group]} · {items.length}</h2>
 {#each items as v (v.id)}
 <div class="survey-choice">
 {#if k==='photos'}<img src={base+'/projects/'+id+'/photos/'+v.id} loading="lazy" alt={v.title}/>{/if}
 <span>{v.title}<small>{v.info}</small></span>
 </div>
 {/each}
 {/if}
 {/each}
 {#if error}<p class="down" role="alert">{error}</p>{/if}
 <button class="btn pri" disabled={busy} onclick={()=>void confirm()}>{tr.survey.confirmAndContinue}</button>
</div></div>
<style>
 h2{margin:20px 0 10px}
 img{width:110px;height:90px;object-fit:contain}
 .pri{margin-top:20px}
 span{overflow-wrap:anywhere}
</style>
