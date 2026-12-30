<script lang="ts">
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { depths, toggle, type Template, type Library, type Depth } from './model';
	import { addToTemplate } from './editor';
	let { t = $bindable(), lib }: { t: Template; lib: Library } = $props();
	let search = $state(''), drag = $state(-1), from = $state('');
	const qs = $derived(Object.fromEntries(lib.questions.map(q => [q.id, q])));
	const available = $derived(lib.questions.filter(q => !q.activation && !lib.topics.find(x => x.id === q.topic)?.vendor && !t.agenda.includes(q.id) && !t.checklist?.includes(q.id) && (q.phase === 'interview' || t.checklist) && q.title.toLowerCase().includes(search.toLowerCase())));
	function move(list: string[], i: number, j: number) {
		if (i < 0 || j < 0 || i >= list.length || j >= list.length) return;
		list.splice(j, 0, list.splice(i, 1)[0]);
	}
	function topic(id: string) {
		t.topics = toggle(t.topics, id);
		if (!t.topics.includes(id)) {
			delete t.depth_overrides[id];
			t.agenda = t.agenda.filter(k => qs[k]?.topic !== id);
			if (t.checklist) t.checklist = t.checklist.filter(k => qs[k]?.topic !== id);
		}
	}
</script>
{#snippet order(list:string[],kind:'agenda'|'checklist',name:string)}
 <h3>{name} · {list.length}</h3>
 {#if !list.length&&kind==='agenda'}<p>{tr.survey.chooseAtLeastOneInterview}</p>{/if}
 {#each list as key,i (key)}
 <div class="survey-choice" role="group" draggable="true" ondragstart={()=>{drag=i;from=kind;}} ondragend={()=>drag=-1} ondragover={e=>e.preventDefault()} ondrop={e=>{e.preventDefault();if(from===kind)move(list,drag,i);drag=-1;}}>
 <span>⠿ &nbsp;{i+1} · {qs[key]?.title??key}</span>
 <button class="btn" aria-label={tr.survey.moveUp} disabled={i===0} onclick={()=>move(list,i,i-1)}>↑</button>
 <button class="btn" aria-label={tr.survey.moveDown} disabled={i===list.length-1} onclick={()=>move(list,i,i+1)}>↓</button>
 <button class="btn" aria-label={tr.survey.removeFromList} onclick={()=>list.splice(i,1)}>×</button>
 </div>
 {/each}
{/snippet}
<label>{tr.survey.templateName}<input class="input" bind:value={t.name}/></label>
<label>{tr.survey.description}<textarea class="input" rows="2" bind:value={t.description}></textarea></label>
<label>{tr.survey.defaultDepth}<select class="input" bind:value={t.depth}>{#each Object.entries(depths) as [k,n] (k)}<option value={k}>{n}</option>{/each}</select></label>
<details>
 <summary>{tr.survey.topicsAndDepth(t.topics.length)}</summary>
 <small>{tr.survey.deselectingRemovesTheRelatedQuestions}</small>
 {#each lib.topics.filter(x=>!x.vendor) as x (x.id)}
 <div class="survey-choice">
 <label><input type="checkbox" checked={t.topics.includes(x.id)} onchange={()=>topic(x.id)}/>{x.title}</label>
 {#if t.topics.includes(x.id)}
 <select class="input" aria-label={tr.survey.depth2(x.title)} value={t.depth_overrides[x.id]??''} onchange={e=>{if(e.currentTarget.value)t.depth_overrides[x.id]=e.currentTarget.value as Depth;else delete t.depth_overrides[x.id];}}>
 <option value="">{tr.survey.defaultOfTheTemplate}</option>{#each Object.entries(depths) as [k,n] (k)}<option value={k}>{n}</option>{/each}
 </select>
 {/if}
 </div>
 {/each}
</details>
<label><input type="checkbox" checked={!!t.checklist} onchange={e=>{if(e.currentTarget.checked)t.checklist=[];else delete t.checklist;}}/> {tr.survey.limitTheTechnicalSurveyTo}</label>
<small>{tr.survey.changeTheOrderByDragging}</small>
<div class="survey-line">
 <input type="search" class="input" aria-label={tr.survey.findAQuestionForThe} placeholder={tr.survey.searchQuestions} bind:value={search}/>
 <select class="input" aria-label={tr.survey.addQuestion} value="" onchange={e=>{if(e.currentTarget.value)addToTemplate(t,qs[e.currentTarget.value]);e.currentTarget.value='';}}>
 <option value="">{tr.survey.addQuestion2}</option>{#each available as q (q.id)}<option value={q.id}>{q.title}</option>{/each}
 </select>
</div>
{@render order(t.agenda,'agenda',tr.survey.interview)}
{#if t.checklist}{@render order(t.checklist,'checklist',tr.survey.checklist)}{/if}
<style>
 .survey-choice {gap:4px}
 .survey-choice[draggable=true] {cursor:grab}
 .survey-line .input {min-width:0}
</style>
