<script lang="ts">
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { untrack } from 'svelte';
	import Dialog from '#lib/components/Dialog.svelte';
	import { owners, label, type Task, type Question } from './model';
	import type { Session } from './session.svelte';

	let { open = $bindable(), initial, id, session, q, topic }: { open: boolean; initial: Task; id: string; session: Session; q: Question; topic: string } = $props();
	const draft = $state(untrack(() => ({ ...initial })));
	const existing = $derived(!!session.data.tasks[id]);

	function save() {
		if (!draft.description.trim()) return;
		session.task(id, { ...draft, due: draft.due || null });
		open = false;
	}
</script>

<Dialog bind:open title={existing?tr.survey.editActionItem:tr.survey.newActionItem} wide>
	<div class="survey survey-dialog">
		<div class="survey-form">
			<div><strong>{label(session.data,draft.context)} · {topic}</strong>{#if q}<p>{q.title}</p>{/if}</div>
			<label>{tr.survey.description}<textarea class="input" rows="2" maxlength="32000" bind:value={draft.description} oninput={()=>draft.approved=false}></textarea></label>
			<div class="survey-grid">
				<label>{tr.survey.responsible}<select class="input" bind:value={draft.owner} onchange={()=>draft.approved=false}>
					{#each Object.entries(owners) as [key,name] (key)}<option value={key}>{name}</option>{/each}
				</select></label>
				<label>{tr.survey.contact}<input class="input" maxlength="32000" bind:value={draft.contact}/></label>
			</div>
			<div class="survey-grid">
				<label>{tr.survey.priority}<select class="input" bind:value={draft.priority}>
					<option value="high">{tr.survey.high}</option><option value="normal">{tr.survey.normal}</option><option value="low">{tr.survey.low}</option>
				</select></label>
				<label>{tr.survey.dueOn}<input type="date" class="input" bind:value={draft.due} oninput={()=>draft.approved=false}/></label>
				<label>{tr.common.reviewStatus}<select class="input" bind:value={draft.status}>
					<option value="open">{tr.common.open}</option><option value="investigating">{tr.survey.inClarification}</option>
					<option value="resolved">{tr.common.done}</option><option value="na">{tr.survey.notApplicable}</option>
				</select></label>
			</div>
			{#if draft.owner==='customer'}
                <label><input type="checkbox" bind:checked={draft.approved}/> {tr.survey.releaseDescriptionAndDateFor}</label>
                <small>{tr.survey.forLinkedQuestionsTheQuestion}</small>
            {/if}
            <label>{tr.survey.resultInternal}<textarea class="input" maxlength="32000" rows="2" bind:value={draft.outcome}></textarea></label>
		</div>
	</div>
	{#snippet actions()}
		<button class="btn" onclick={()=>open=false}>{tr.common.cancel}</button>
		<button class="btn pri" disabled={!draft.description.trim()} onclick={save}>{existing?tr.common.save:tr.survey.recordActionItem}</button>
	{/snippet}
</Dialog>
