<script lang="ts">
	import { categories, depths, disclosures, kinds, phases, newId, toggle, type Question, type Library, type Choice } from './model';
	import { types } from './editor';
	let { q = $bindable(), lib, locked = false, quick = false }: { q: Question; lib: Library; locked?: boolean; quick?: boolean } = $props();
	let find = $state('');
	function choice(label = ''): Choice { return { id: 'v' + newId(), label }; }
	function format(type: string) {
		q.answer = { type, allow_unknown: true };
		if (type.includes('choice')) q.answer.choices = [choice(), choice()];
		if (type === 'table') q.answer.columns = [{ ...choice('Bezeichnung'), type: 'short_text' }, { ...choice('Anzahl'), type: 'number' }];
		if (type === 'object_reference') { q.answer.object_type = 'room'; q.scope = 'object'; q.object_type = 'rack'; }
	}
	function topic(id: string) {
		const t = lib.topics.find(t => t.id === id)!;
		q.topic = id; q.domain = t.domain;
		q.vendors = { current: [], target: t.vendor ? [t.vendor] : [] };
	}
</script>

{#snippet choices(items:Choice[],exclusive:boolean)}
 {#each items as c,i (c.id)}
 <div class="survey-line">
 <input class="input" aria-label="Antwortoption {i+1}" placeholder="Antwortoption {i+1}" bind:value={c.label}/>
 {#if exclusive}<label><input type="checkbox" checked={q.answer.exclusive_choices?.includes(c.id)} onchange={()=>q.answer.exclusive_choices=toggle(q.answer.exclusive_choices??[],c.id)}/> Exklusiv</label>{/if}
 <button class="btn" disabled={items.length<=2} aria-label="Option entfernen" onclick={()=>{items.splice(i,1);if(exclusive&&q.answer.exclusive_choices)q.answer.exclusive_choices=q.answer.exclusive_choices.filter(v=>v!==c.id);}}>×</button>
 </div>
 {/each}
 <button class="btn out" onclick={()=>items.push(choice())}>+ Antwortoption</button>
{/snippet}

<label>Fragetext<input class="input" placeholder="Was möchtest du wissen?" bind:value={q.title}/></label>
{#if q.title&&!q.title.endsWith('?')}<small>Bitte mit einem Fragezeichen abschliessen.</small>{/if}
<div class="survey-grid">
 <label>Thema<select class="input" value={q.topic} onchange={e=>topic(e.currentTarget.value)}>
 {#each lib.topics.filter(t=>!quick||!t.vendor) as t (t.id)}<option value={t.id}>{t.title}</option>{/each}
 </select></label>
 <label>Antworttyp<select class="input" disabled={locked} value={q.answer.type} onchange={e=>format(e.currentTarget.value)}>
 {#each Object.entries(types) as [key,name] (key)}{#if !quick||key!=='object_reference'}<option value={key}>{name}</option>{/if}{/each}
 </select></label>
 {#if ['number','range'].includes(q.answer.type)}<label>Einheit<input class="input" disabled={locked} bind:value={q.answer.unit}/></label>{/if}
</div>
{#if q.answer.choices}{@render choices(q.answer.choices,q.answer.type==='multiple_choice')}{/if}
{#if q.answer.columns}
 {#each q.answer.columns as col,i (col.id)}
 <div class="survey-line">
 <input class="input" aria-label="Spalte {i+1}" bind:value={col.label}/>
 <select class="input" aria-label="Spaltentyp {i+1}" disabled={locked} value={col.type} onchange={e=>{col.type=e.currentTarget.value;if(col.type==='single_choice')col.choices=[choice(),choice()];else delete col.choices;}}>
 {#each ['short_text','number','date','single_choice'] as key (key)}<option value={key}>{types[key as keyof typeof types]}</option>{/each}
 </select>
 <button class="btn" disabled={locked||q.answer.columns.length<=2} onclick={()=>q.answer.columns?.splice(i,1)}>Entfernen</button>
 </div>
 {#if col.choices}{@render choices(col.choices,false)}{/if}
 {/each}
 <button class="btn out" onclick={()=>q.answer.columns?.push({...choice(),type:'short_text'})}>+ Spalte</button>
{/if}
<div class="survey-grid">
 <label>Kategorie<select class="input" bind:value={q.category}>{#each Object.entries(categories) as [key,name] (key)}<option value={key}>{name}</option>{/each}</select></label>
 <label>Sichtbarkeit<select class="input" bind:value={q.visibility}>{#each Object.entries(disclosures) as [key,name] (key)}<option value={key}>{name}</option>{/each}</select></label>
 {#if !quick}
 <label>Geltungsbereich<select class="input" disabled={locked||q.answer.type==='object_reference'} value={q.scope} onchange={e=>{q.scope=e.currentTarget.value as Question['scope'];if(q.scope==='object')q.object_type='rack';else delete q.object_type;}}>
 <option value="project">Projekt</option><option value="site">Standort</option><option value="object">Objekt</option>
 </select></label>
 {#if q.scope==='object'}<label>Objekttyp<select class="input" bind:value={q.object_type} disabled={locked}>{#each Object.entries(kinds) as [k,n] (k)}<option value={k}>{n}</option>{/each}</select></label>{/if}
 <label>Phase<select class="input" bind:value={q.phase}>{#each Object.entries(phases) as [k,n] (k)}{#if k!=='all'}<option value={k}>{n}</option>{/if}{/each}</select></label>
 <label>Tiefe<select class="input" bind:value={q.depth}>{#each Object.entries(depths) as [k,n] (k)}<option value={k}>{n}</option>{/each}</select></label>
 <label>Priorität<select class="input" bind:value={q.importance}><option value="high">Hoch</option><option value="normal">Normal</option><option value="low">Tief</option></select></label>
 {/if}
</div>
<div class="survey-choices">
 <label><input type="checkbox" bind:checked={q.required}/> Pflichtfrage</label>
 <label><input type="checkbox" bind:checked={q.planning_critical}/> Planungsrelevant</label>
 {#if !quick}<label><input type="checkbox" checked={!!q.activation} onchange={e=>{if(e.currentTarget.checked)q.activation='conditional';else delete q.activation;}}/> Nur durch Regel</label>{/if}
</div>
{#if !quick}
 {@const vendor=lib.topics.find(t=>t.id===q.topic)?.vendor}
 {#if vendor}
 <div class="survey-line">
 {#each ['current','target'] as k (k)}
 {@const side=k as 'current'|'target'}
 <label><input type="checkbox" checked={q.vendors[side].includes(vendor)} onchange={()=>q.vendors[side]=toggle(q.vendors[side],vendor)}/>{side==='current'?'IST':'SOLL'}</label>
 {/each}
 </div>
 {/if}
 <label>Interner Gesprächshinweis<textarea class="input" rows="2" bind:value={q.guidance}></textarea></label>
 <details><summary>Fachhinweise · {q.knowledge.length}</summary>
 <input class="input" type="search" placeholder="Hinweise suchen" bind:value={find}/>
 {#each lib.knowledge.filter(h=>q.knowledge.includes(h.id)||h.title.toLowerCase().includes(find.toLowerCase())) as h (h.id)}
 <label class="survey-choice"><input type="checkbox" checked={q.knowledge.includes(h.id)} onchange={()=>q.knowledge=toggle(q.knowledge,h.id)}/>{h.title}</label>
 {/each}</details>
 {#if locked}<small>Bei neuer Bedeutung, Einheit oder neuem Antworttyp die Frage duplizieren. Die Kopie erhält eine eigene Kennung.</small>{/if}
{/if}
