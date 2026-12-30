<script lang="ts">
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { depths, toggle, type Library, type Rule, type Condition, type Question, type Action } from './model';
	import { operators, actions, action, relate, type Catalog } from './editor';
	let { r = $bindable(), lib, config }: { r: Rule; lib: Library; config: Catalog } = $props();
	let query = $state('');
	const qs = $derived(Object.fromEntries(lib.questions.map(q => [q.id, q])));
	function update() { relate(r, lib, config.relations); }
	function condition(c: Condition, q: Question, op: string) {
		c.question = q.id; c.operator = op; delete c.value;
		const a = q.answer;
		if (['between', 'overlaps'].includes(op)) c.value = a.type === 'date' ? ['', ''] : [0, 0];
		else if (needsValue(op)) {
			if (a.type === 'boolean') c.value = true;
			else if (a.type === 'multiple_choice' && op.includes('equals')) c.value = [a.choices![0].id];
			else c.value = a.choices?.[0]?.id ?? (['number', 'range', 'table'].includes(a.type) ? 0 : '');
		}
		update();
	}
	function needsValue(op: string) { return !config.states.includes(op) && !['present', 'absent', 'outstanding', 'available', 'empty', 'non_empty'].includes(op); }
	function available(item: { id: string; title: string }, chosen?: string) {
		return !query || item.id === chosen || (item.title + ' ' + item.id).toLowerCase().includes(query.trim().toLowerCase());
	}
	function targets(a: Action) {
		if (a.type === 'show_guidance') return lib.knowledge;
		if (['suggest_depth', 'activate_topic'].includes(a.type)) return lib.topics;
		return lib.questions.filter(q => a.type !== 'request_document' || q.answer.type === 'document_request');
	}
</script>

<label>{tr.survey.ruleName}<input class="input" bind:value={r.name}/></label>
<input class="input" type="search" placeholder={tr.survey.narrowDownQuestionsAndTargets} aria-label={tr.survey.narrowDownQuestionsAndTargets} bind:value={query}/>
<div class="survey-grid">
 <label>{tr.survey.if}<select class="input" bind:value={r.match}><option value="all">{tr.survey.allConditionsAnd}</option><option value="any">{tr.survey.oneConditionOr}</option></select></label>
 {#if r.scope!=='project'}
 <label>{tr.survey.evaluation}<select class="input" bind:value={r.aggregation}><option value="local">{tr.survey.individually}</option><option value="any">{tr.survey.atLeastOneMatch}</option><option value="all">{tr.survey.allMustApply}</option></select></label>
 {/if}
</div>
{#each r.conditions as c,i (i)}
 {@const q=qs[c.question]}
 <div class="rule-row">
 <div class="survey-line">
 <select class="input" aria-label={tr.survey.condition2(i+1)} value={c.question} onchange={e=>condition(c,qs[e.currentTarget.value],'answered')}>
 {#each lib.questions.filter(item=>available(item,c.question)) as item (item.id)}<option value={item.id}>{item.title}</option>{/each}
 </select>
 <button class="btn" aria-label={tr.survey.removeCondition} disabled={r.conditions.length===1} onclick={()=>{r.conditions.splice(i,1);update();}}>×</button>
 </div>
 {#if q}
 <div class="survey-line">
 <select class="input" aria-label={tr.survey.comparison(i+1)} value={c.operator} onchange={e=>condition(c,q,e.currentTarget.value)}>
 {#each [...config.states,...Object.keys(config.operators).filter(k=>config.operators[k].includes(q.answer.type))] as op (op)}
 <option value={op}>{operators[op]}</option>
 {/each}
 </select>
 {#if needsValue(c.operator)}
 {#if q.answer.type==='boolean'}
 <select class="input" aria-label={tr.survey.value(i+1)} bind:value={c.value}><option value={true}>{tr.survey.yes}</option><option value={false}>{tr.survey.no}</option></select>
 {:else if q.answer.choices&&Array.isArray(c.value)}
 {#each q.answer.choices as x (x.id)}
 <label><input type="checkbox" checked={(c.value as string[]).includes(x.id)} onchange={()=>c.value=toggle(c.value as string[],x.id)}/>{x.label}</label>
 {/each}
 {:else if q.answer.choices}
 <select class="input" aria-label={tr.survey.value(i+1)} bind:value={c.value}>{#each q.answer.choices as x (x.id)}<option value={x.id}>{x.label}</option>{/each}</select>
 {:else if Array.isArray(c.value)}
 {#each [0,1] as index (index)}
 <input class="input" aria-label={index?tr.survey.to:tr.survey.from} type={q.answer.type==='date'?'date':'number'} value={c.value[index]} oninput={e=>{if(Array.isArray(c.value))c.value[index]=q.answer.type==='date'?e.currentTarget.value:e.currentTarget.valueAsNumber;}}/>
 {/each}
 {:else if ['number','range','table'].includes(q.answer.type)}
 <input class="input" type="number" aria-label={tr.survey.value(i+1)} bind:value={c.value}/>
 {:else}
 <input class="input" type={q.answer.type==='date'?'date':'text'} aria-label={tr.survey.value(i+1)} value={String(c.value??'')} oninput={e=>c.value=e.currentTarget.value}/>
 {/if}
 {/if}
 </div>
 {:else}<p class="down">{tr.survey.questionMissingPleaseChooseAgain}</p>{/if}
 </div>
{/each}
<button class="btn out" onclick={()=>r.conditions.push({question:lib.questions[0].id,operator:'answered'})}>{tr.survey.condition3}</button>
<h3>{tr.survey.then}</h3>
{#each r.actions as a,i (i)}
 <div class="rule-row">
 <div class="survey-line">
 <select class="input" aria-label={tr.survey.action(i+1)} value={a.type} onchange={e=>{r.actions[i]=action(e.currentTarget.value,lib);update();}}>
 {#each Object.entries(actions) as [k,n] (k)}<option value={k}>{n}</option>{/each}
 </select>
 <button class="btn" aria-label={tr.survey.removeAction} disabled={r.actions.length===1} onclick={()=>r.actions.splice(i,1)}>×</button>
 </div>
 {#if a.type==='raise_finding'}
 <select class="input" aria-label={tr.survey.severity} bind:value={a.severity}><option value="warning">{tr.survey.warning}</option><option value="conflict">{tr.survey.conflict}</option></select>
 <input class="input" aria-label={tr.survey.finding} placeholder={tr.survey.finding} bind:value={a.message}/>
 {:else if a.type==='suggest_task'}<input class="input" aria-label={tr.survey.suggestedActionItem} placeholder={tr.survey.suggestedActionItem} bind:value={a.title}/>
 {:else}
 <select class="input" aria-label={tr.survey.target(i+1)} value={a.target} onchange={e=>{a.target=e.currentTarget.value;delete a.apply_to;update();}}>
 {#each targets(a).filter(t=>available(t,a.target)) as t (t.id)}<option value={t.id}>{t.title}</option>{/each}
 </select>
 {#if a.type==='suggest_depth'}<select class="input" aria-label={tr.survey.targetDepth} bind:value={a.target_depth}>{#each Object.entries(depths) as [k,n] (k)}<option value={k}>{n}</option>{/each}</select>{/if}
 {/if}
 {#if a.requires_acceptance}<small>{tr.survey.youDecideDuringTheAssessment}</small>{/if}
 </div>
{/each}
<button class="btn out" onclick={()=>r.actions.push(action('suggest_task',lib))}>{tr.survey.action2}</button>
<style>
 .rule-row { padding:8px 0 14px; border-top:1px solid var(--line) }
 .survey-line { margin:6px 0 }
 .survey-line .input {min-width:0}
</style>
