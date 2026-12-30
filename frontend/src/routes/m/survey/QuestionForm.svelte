<script lang="ts">
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { categories, depths, disclosures, kinds, phases, newId, toggle, type Question, type Library, type Choice } from './model';
	import { types } from './editor';
	let { q = $bindable(), lib, locked = false, quick = false }: { q: Question; lib: Library; locked?: boolean; quick?: boolean } = $props();
	let find = $state('');
	function choice(label = ''): Choice { return { id: 'v' + newId(), label }; }
	function format(type: string) {
		q.answer = { type, allow_unknown: true };
		if (type.includes('choice')) q.answer.choices = [choice(), choice()];
		if (type === 'table') q.answer.columns = [{ ...choice(tr.survey.label), type: 'short_text' }, { ...choice(tr.survey.quantity), type: 'number' }];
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
 <input class="input" aria-label={tr.survey.answerOption(i+1)} placeholder={tr.survey.answerOption(i+1)} bind:value={c.label}/>
 {#if exclusive}<label><input type="checkbox" checked={q.answer.exclusive_choices?.includes(c.id)} onchange={()=>q.answer.exclusive_choices=toggle(q.answer.exclusive_choices??[],c.id)}/> {tr.survey.exclusive}</label>{/if}
 <button class="btn" disabled={items.length<=2} aria-label={tr.survey.removeOption} onclick={()=>{items.splice(i,1);if(exclusive&&q.answer.exclusive_choices)q.answer.exclusive_choices=q.answer.exclusive_choices.filter(v=>v!==c.id);}}>×</button>
 </div>
 {/each}
 <button class="btn out" onclick={()=>items.push(choice())}>{tr.survey.answerOption2}</button>
{/snippet}

<label>{tr.survey.questionText}<input class="input" placeholder={tr.survey.whatDoYouWantTo} bind:value={q.title}/></label>
{#if q.title&&!q.title.endsWith('?')}<small>{tr.survey.pleaseEndWithAQuestion}</small>{/if}
<div class="survey-grid">
 <label>{tr.survey.topic2}<select class="input" value={q.topic} onchange={e=>topic(e.currentTarget.value)}>
 {#each lib.topics.filter(t=>!quick||!t.vendor) as t (t.id)}<option value={t.id}>{t.title}</option>{/each}
 </select></label>
 <label>{tr.survey.answerType}<select class="input" disabled={locked} value={q.answer.type} onchange={e=>format(e.currentTarget.value)}>
 {#each Object.entries(types) as [key,name] (key)}{#if !quick||key!=='object_reference'}<option value={key}>{name}</option>{/if}{/each}
 </select></label>
 {#if ['number','range'].includes(q.answer.type)}<label>{tr.survey.unit}<input class="input" disabled={locked} bind:value={q.answer.unit}/></label>{/if}
</div>
{#if q.answer.choices}{@render choices(q.answer.choices,q.answer.type==='multiple_choice')}{/if}
{#if q.answer.columns}
 {#each q.answer.columns as col,i (col.id)}
 <div class="survey-line">
 <input class="input" aria-label={tr.survey.column(i+1)} bind:value={col.label}/>
 <select class="input" aria-label={tr.survey.columnType(i+1)} disabled={locked} value={col.type} onchange={e=>{col.type=e.currentTarget.value;if(col.type==='single_choice')col.choices=[choice(),choice()];else delete col.choices;}}>
 {#each ['short_text','number','date','single_choice'] as key (key)}<option value={key}>{types[key as keyof typeof types]}</option>{/each}
 </select>
 <button class="btn" disabled={locked||q.answer.columns.length<=2} onclick={()=>q.answer.columns?.splice(i,1)}>{tr.common.remove}</button>
 </div>
 {#if col.choices}{@render choices(col.choices,false)}{/if}
 {/each}
 <button class="btn out" onclick={()=>q.answer.columns?.push({...choice(),type:'short_text'})}>{tr.survey.column2}</button>
{/if}
<div class="survey-grid">
 <label>{tr.survey.category}<select class="input" bind:value={q.category}>{#each Object.entries(categories) as [key,name] (key)}<option value={key}>{name}</option>{/each}</select></label>
 <label>{tr.survey.visibility}<select class="input" bind:value={q.visibility}>{#each Object.entries(disclosures) as [key,name] (key)}<option value={key}>{name}</option>{/each}</select></label>
 {#if !quick}
 <label>{tr.survey.appliesTo}<select class="input" disabled={locked||q.answer.type==='object_reference'} value={q.scope} onchange={e=>{q.scope=e.currentTarget.value as Question['scope'];if(q.scope==='object')q.object_type='rack';else delete q.object_type;}}>
 <option value="project">{tr.common.project}</option><option value="site">{tr.survey.site2}</option><option value="object">{tr.survey.object}</option>
 </select></label>
 {#if q.scope==='object'}<label>{tr.survey.objectType}<select class="input" bind:value={q.object_type} disabled={locked}>{#each Object.entries(kinds) as [k,n] (k)}<option value={k}>{n}</option>{/each}</select></label>{/if}
 <label>{tr.survey.phase}<select class="input" bind:value={q.phase}>{#each Object.entries(phases) as [k,n] (k)}{#if k!=='all'}<option value={k}>{n}</option>{/if}{/each}</select></label>
 <label>{tr.survey.depth}<select class="input" bind:value={q.depth}>{#each Object.entries(depths) as [k,n] (k)}<option value={k}>{n}</option>{/each}</select></label>
 <label>{tr.survey.priority}<select class="input" bind:value={q.importance}><option value="high">{tr.survey.high}</option><option value="normal">{tr.survey.normal}</option><option value="low">{tr.survey.low}</option></select></label>
 {/if}
</div>
<div class="survey-choices">
 <label><input type="checkbox" bind:checked={q.required}/> {tr.survey.mandatoryQuestion}</label>
 <label><input type="checkbox" bind:checked={q.planning_critical}/> {tr.survey.relevantForPlanning}</label>
 {#if !quick}<label><input type="checkbox" checked={!!q.activation} onchange={e=>{if(e.currentTarget.checked)q.activation='conditional';else delete q.activation;}}/> {tr.survey.onlyByRule}</label>{/if}
</div>
{#if !quick}
 {@const vendor=lib.topics.find(t=>t.id===q.topic)?.vendor}
 {#if vendor}
 <div class="survey-line">
 {#each ['current','target'] as k (k)}
 {@const side=k as 'current'|'target'}
 <label><input type="checkbox" checked={q.vendors[side].includes(vendor)} onchange={()=>q.vendors[side]=toggle(q.vendors[side],vendor)}/>{categories[side==='current'?'current_state':'target_state']}</label>
 {/each}
 </div>
 {/if}
 <label>{tr.survey.internalInterviewNote}<textarea class="input" rows="2" bind:value={q.guidance}></textarea></label>
 <details><summary>{tr.survey.guidance2(q.knowledge.length)}</summary>
 <input class="input" type="search" placeholder={tr.survey.searchGuidance} bind:value={find}/>
 {#each lib.knowledge.filter(h=>q.knowledge.includes(h.id)||h.title.toLowerCase().includes(find.toLowerCase())) as h (h.id)}
 <label class="survey-choice"><input type="checkbox" checked={q.knowledge.includes(h.id)} onchange={()=>q.knowledge=toggle(q.knowledge,h.id)}/>{h.title}</label>
 {/each}</details>
 {#if locked}<small>{tr.survey.duplicateTheQuestionIfThe}</small>{/if}
{/if}
