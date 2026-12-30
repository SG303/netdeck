<script lang="ts">
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { onMount, untrack } from 'svelte';
	import { api } from '#lib/api.ts';
	import Dialog from '#lib/components/Dialog.svelte';
	import { base, empty, errorText, toggle, type Answer, type Value, type Library, type Row, type Entry, type Item } from './model';
	import { actions as descriptions, type Section, type Personal } from './editor';
	import Input from './Input.svelte';
	let { open = $bindable(), lib, section, id, draft }: { open: boolean; lib: Library; section: Section; id: string; draft: { revision: number; generation: number; personal: Personal } } = $props();
	let accepted = $state<string[]>([]);
	let template = $state(untrack(() => section === 'templates' ? id : 'template.intro'));
	const focus = $derived(section === 'questions' ? [id] : section === 'rules' ? lib.rules.find(r => r.id === id)?.conditions.map(c => c.question) ?? [] : section === 'topics' ? lib.questions.filter(q => q.topic === id && !q.activation).map(q => q.id) : []);
	let answers = $state.raw<Record<string, Answer>>({}), error = $state(''), busy = $state(false), seq = 0;
	let result = $state.raw<{ rows: Row[]; entries: Entry[]; objects: Record<string, Item> }>();
	const qs = $derived(Object.fromEntries(lib.questions.map(q => [q.id, q])));
	const rows = $derived(result?.rows.filter(r => !focus.length || focus.includes(r.id) || r.reasons.length) || []);
	function change(key: string, value: Value, partial = false, state?: Answer['state']) {
		answers = { ...answers, [key]: { ...empty, value, state: state ?? (partial || value === null ? 'unanswered' : 'answered') } };
		void simulate();
	}
	async function simulate() {
		const n = ++seq; busy = true; error = '';
		try {
			const next = await api.post<NonNullable<typeof result>>(base + '/library/preview', { ...draft, template, focus, answers, accepted });
			if (n === seq) result = next;
		} catch (e) { if (n === seq) error = errorText(e); }
		finally { if (n === seq) busy = false; }
	}
	function message(e: Entry) {
		if (e.type === 'raise_finding') return e.message;
		if (e.type === 'suggest_task') return e.title;
		if (e.type === 'show_guidance') return lib.knowledge.find(h => h.id === e.target)?.text;
		return lib.topics.find(t => t.id === e.target)?.title;
	}
	onMount(() => { void simulate(); });
</script>
<Dialog bind:open title={tr.survey.previewWithTestAnswers} wide>
 <div class="survey survey-dialog">
 <div class="survey-line">
 <select class="input" aria-label={tr.survey.testTemplate} bind:value={template} onchange={()=>{answers={};accepted=[];void simulate();}}>
 {#each lib.templates as t (t.id)}<option value={t.id}>{t.name}</option>{/each}
 </select>
 <button class="btn out" onclick={()=>{answers={};accepted=[];void simulate();}}>{tr.survey.clearAnswers}</button>
 </div>
 <small>{tr.survey.oneExampleSiteNothingIs}{focus.length?tr.survey.triggersAndFollowUpQuestions:''}</small>
 {#if error}<p role="alert" class="down">{error}</p>{/if}
 {#if result}
 {#if section==='knowledge'}
 {@const hint=lib.knowledge.find(h=>h.id===id)}
 <h3>{hint?.title}</h3><p>{hint?.text}</p>
 {:else}
 <div class="simulation">
 <div>
 {#each rows as row (row.context+row.id)}
 {@const key=row.context+':'+row.id}
 {@const q=qs[row.id]}
 <section class="survey-question">
 <small>{lib.topics.find(t=>t.id===q.topic)?.title}{row.required?tr.survey.mandatorySuffix:''}</small>
 <h3>{q.title}</h3>
 {#each row.reasons as why (why.rule)}<small>{tr.survey.activeBecauseOf(why.title)}</small>{/each}
 <Input {q} objects={result.objects} context={row.context} value={answers[key]?.value??null} change={(value:Value,partial?:boolean)=>change(key,value,partial)}/>
 <select aria-label={tr.survey.testStatus} class="input" value={answers[key]?.state??'unanswered'} onchange={e=>change(key,null,false,e.currentTarget.value as Answer['state'])}>
 <option value="unanswered">{tr.common.open}</option><option disabled value="answered">{tr.survey.recorded}</option><option value="unknown">{tr.survey.unknown}</option><option value="na">{tr.survey.notApplicable}</option><option value="clarify">{tr.survey.clarify}</option>
 </select>
 </section>
 {/each}
 </div>
 <aside>
 <h3>{tr.survey.effects}{busy?' …':''}</h3>
 <p>{tr.survey.visibleQuestionsMandatoryQuestions(rows.length, rows.filter(r=>r.required).length)}</p>
 {#each rows.filter(row=>row.reasons.length) as row (row.context+row.id)}
 <p><b>{row.required?tr.survey.mandatoryQuestion:tr.survey.followUpQuestion}</b><br/>{qs[row.id].title}</p>
 {/each}
 {#each result.entries as entry (entry.id)}<p><b>{descriptions[entry.type]}</b><br/>{message(entry)}</p>
 {#if entry.type==='activate_topic'||entry.type==='suggest_depth'}
 <button class="btn out" onclick={()=>{accepted=toggle(accepted,entry.id);void simulate();}}>{accepted.includes(entry.id)?tr.survey.takeBack:tr.survey.applyAsATest}</button>
 {/if}{/each}
 </aside>
 </div>
 {/if}
 {:else if busy}<p>{tr.survey.checkingLibrary}</p>{/if}
 </div>
 {#snippet actions()}<button class="btn pri" onclick={()=>open=false}>{tr.survey.closePreview}</button>{/snippet}
</Dialog>
<style>
 .simulation{display:grid;grid-template-columns:minmax(0,2fr) minmax(200px,1fr);gap:24px}
 aside{position:sticky;top:0;align-self:start;max-height:410px;overflow:auto;padding:12px;background:var(--surface);border-radius:8px}
 aside h3{margin:0}
</style>
