<script lang="ts">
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

<Dialog bind:open title={existing?'Pendenz bearbeiten':'Neue Pendenz'} wide>
	<div class="survey survey-dialog">
		<div class="survey-form">
			<div><strong>{label(session.data,draft.context)} · {topic}</strong>{#if q}<p>{q.title}</p>{/if}</div>
			<label>Beschreibung<textarea class="input" rows="2" maxlength="32000" bind:value={draft.description} oninput={()=>draft.approved=false}></textarea></label>
			<div class="survey-grid">
				<label>Zuständig<select class="input" bind:value={draft.owner} onchange={()=>draft.approved=false}>
					{#each Object.entries(owners) as [key,name] (key)}<option value={key}>{name}</option>{/each}
				</select></label>
				<label>Kontakt<input class="input" maxlength="32000" bind:value={draft.contact}/></label>
			</div>
			<div class="survey-grid">
				<label>Priorität<select class="input" bind:value={draft.priority}>
					<option value="high">Hoch</option><option value="normal">Normal</option><option value="low">Tief</option>
				</select></label>
				<label>Fällig am<input type="date" class="input" bind:value={draft.due} oninput={()=>draft.approved=false}/></label>
				<label>Bearbeitungsstand<select class="input" bind:value={draft.status}>
					<option value="open">Offen</option><option value="investigating">In Abklärung</option>
					<option value="resolved">Erledigt</option><option value="na">Nicht zutreffend</option>
				</select></label>
			</div>
			{#if draft.owner==='customer'}
                <label><input type="checkbox" bind:checked={draft.approved}/> Beschreibung und Termin für den Kunden freigeben</label>
                <small>Bei verknüpften Fragen muss auch die Frage für den Kundenbericht freigegeben sein.</small>
            {/if}
            <label>Ergebnis · intern<textarea class="input" maxlength="32000" rows="2" bind:value={draft.outcome}></textarea></label>
		</div>
	</div>
	{#snippet actions()}
		<button class="btn" onclick={()=>open=false}>Abbrechen</button>
		<button class="btn pri" disabled={!draft.description.trim()} onclick={save}>{existing?'Speichern':'Pendenz erfassen'}</button>
	{/snippet}
</Dialog>
