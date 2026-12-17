<script lang="ts">
	import Input from './Input.svelte';
	import Reasons from './Reasons.svelte';
	import { categories, disclosures, empty, label, type Answer, type Library, type Question, type Row, type Task, newTask, type Value } from './model';
	import type { Session } from './session.svelte';

	let { q, context, session, lib, knowledge, sources, photoTargets, topic, row, qs, jump, editTask, showPhotos }: {
		knowledge: Record<string, Library['knowledge'][number]>; sources: Record<string, Library['sources'][number]>;
		photoTargets: Set<string>;
		showPhotos: (target: string) => void; row: Row; qs: Record<string, Question>; jump: (key: string) => void; editTask: (task: Task) => void;
		q: Question; context: string; session: Session; lib: Library; topic: string;
	} = $props();
	const data = $derived(session.data);
	const key = $derived(context + ':' + q.id);
	const site = $derived(q.scope === 'site' && context !== 'project');
	const inherited = $derived(site && !data.answers[key]);
	const a = $derived(data.answers[inherited ? 'project:' + q.id : key] ?? empty);
	const hints = $derived(q.knowledge.map(id => knowledge[id]));
	const references = $derived([...new Set([...q.sources, ...hints.flatMap(h => h.sources)])].map(id => sources[id]));
	const classes: Record<string, string> = { best_practice: 'Empfehlung', technical_prerequisite: 'Technische Voraussetzung', vendor_recommendation: 'Herstellerempfehlung', personal_experience: 'Erfahrungswert' };
	const states = { unanswered: 'Offen', answered: 'Erfasst', unknown: 'Unbekannt', na: 'Nicht zutreffend', clarify: 'Abklären' };

	let promotion = $state(''), promoting = $state(false);
	async function promote() {
		promoting = true;
		try { await session.addQuestion(undefined, false, q.id); promotion = 'In der Bibliothek gespeichert.'; }
		catch (e) { promotion = e instanceof Error ? e.message : 'Frage prüfen.'; }
		finally { promoting = false; }
	}
	function edit(patch: Partial<Answer>) {
		session.answer(key, { ...a, ...patch });
	}
	function change(value: Value, incomplete = false) {
		edit({ value, state: value === null || incomplete ? 'unanswered' : 'answered' });
	}
</script>

<section class="survey-question" data-question={q.id} data-answer={key} aria-label={q.title}>
	<div class="survey-line survey-meta">
		<span>{topic}</span><span>{categories[q.category]}</span>
		{#if row.required}<span class="survey-required">Pflicht</span>{/if}
		{#if context!=='project'}<span>{label(data,context)}</span>{/if}
		{#if q.scope==='site'}
			{#if !site}<span>Gemeinsam</span>
			{:else if inherited}<span>Vom Projekt übernommen</span>
			{:else}<button class="btn out" onclick={()=>session.answer(key,null)}>Projektwert übernehmen</button>{/if}
		{/if}
	</div>
	<h3>{q.title}</h3>
	{#if row.reasons.length}<Reasons {data} {qs} {jump} reasons={row.reasons}/>{/if}
	{#if row.pending}
		<div class="survey-confirm"><b>Zur Bestätigung</b> · Die frühere Antwort wird erst nach Bestätigung oder Änderung berücksichtigt.
			<button class="btn out" onclick={()=>session.confirm(key)}>Antwort bestätigen</button>
		</div>
	{/if}
	<Input {q} {context} objects={data.objects} value={a.value} {change}/>
	<div class="survey-line survey-tools">
		<select aria-label="Antwortstatus" value={a.state} onchange={e=>edit({state:e.currentTarget.value as Answer['state'],value:null})}>
			{#each Object.entries(states) as [id,name] (id)}
				{#if id!=='answered'||a.state==='answered'}<option value={id}>{name}</option>{/if}
			{/each}
		</select>
		<label><input type="checkbox" checked={a.later} onchange={e=>edit({later:e.currentTarget.checked})}/>Später</label>
		<button class="survey-task-link" onclick={()=>showPhotos('question:'+key)}>Fotos{photoTargets.has('question:'+key)?' •':''}</button>
		{#if promotion}<small>{promotion}</small>{/if}
		{#if session.promotable.includes(q.id)}
			<button class="survey-task-link" disabled={promoting} onclick={()=>void promote()}>In Bibliothek übernehmen</button>
		{/if}
  <button class="survey-task-link" onclick={()=>editTask(newTask(key,q.title))}>+ Pendenz</button>
		{#if q.guidance || hints.length || references.length}
			<details>
				<summary>Gesprächshilfe</summary>
				{#if q.guidance}<p>{q.guidance}</p>{/if}
				{#each hints as hint (hint.id)}<p><b>{classes[hint.classification]} · {hint.title}</b> · {hint.text}</p>{/each}
				{#each references as source (source.id)}
					<a class="survey-ref" href={source.url} target="_blank" rel="noreferrer">{source.publisher} · {source.title} ↗ · geprüft am {source.checked_on}</a>
				{/each}
			</details>
		{/if}
	</div>
	<details>
		<summary>{a.comment?'Mit Kommentar':'Kommentar'} & Angaben · {disclosures[a.visibility??q.visibility]}</summary>
		<div class="survey-grid">
			<label>Herkunft<select class="input" value={a.origin} onchange={e=>edit({origin:e.currentTarget.value})}>
				<option value="">Offen</option>
				{#each Object.entries(lib.metadata.origins) as [id,name] (id)}<option value={id}>{name}</option>{/each}
			</select></label>
			<label>Priorität<select class="input" value={a.priority} onchange={e=>edit({priority:e.currentTarget.value})}>
				<option value="">Offen</option><option value="must">Muss</option><option value="should">Soll</option><option value="optional">Optional</option>
			</select></label>
			<label>Sichtbarkeit<select class="input" value={a.visibility??''} onchange={e=>edit({visibility:e.currentTarget.value as Answer['visibility']||null})}>
				<option value="">Vorgabe · {disclosures[q.visibility]}</option>
				{#each Object.entries(disclosures) as [id,name] (id)}<option value={id}>{name}</option>{/each}
			</select></label>
		</div>
		<label>Interner Kommentar<textarea rows="2" class="input" maxlength="32000" value={a.comment} oninput={e=>edit({comment:e.currentTarget.value})}></textarea></label>
	</details>
</section>
