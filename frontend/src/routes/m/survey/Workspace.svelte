<script lang="ts">
	import { beforeNavigate, goto } from '$app/navigation';
	import { onMount, untrack, tick } from 'svelte';
	import PageHeader from '#lib/components/PageHeader.svelte';
	import Icon from '#lib/components/Icon.svelte';
	import { kinds, phases, label, disclosures, states, newId, type Task, type Answer, type Position, type Saved } from './model';
	import { Session } from './session.svelte';
	import Completion from './Completion.svelte';
	import type { Issue } from './report';
	import Inventory from './Inventory.svelte';
	import Gallery from './Gallery.svelte';
	import Question from './Question.svelte';
	import Dialog from '#lib/components/Dialog.svelte';
	import QuestionForm from './QuestionForm.svelte';
	import { newQuestion } from './editor';
	import Settings from './Settings.svelte';
	import Advisor from './Advisor.svelte';
	import TaskEditor from './TaskEditor.svelte';
	import { ui, saveUi } from '#lib/ui.svelte.ts';

	let { id, initial }: { id: string; initial: Saved } = $props();
	const session = untrack(() => new Session(id, initial));
	const lib = $derived(session.library);
	const qs = $derived(Object.fromEntries(lib.questions.map(q => [q.id, q])));
	const topics = $derived(Object.fromEntries(lib.topics.map(t => [t.id, t.title])));
	const data = $derived(session.data);
	const knowledge = $derived(Object.fromEntries(lib.knowledge.map(k => [k.id, k])));
	const sources = $derived(Object.fromEntries(lib.sources.map(s => [s.id, s])));
	const photoTargets = $derived(new Set(Object.values(data.photos).map(p => p.target)));
	const fields = $derived(data.fields);
	const pos = $derived(fields.position);
	const ev = $derived(session.evaluation);
	let panel = $state<'project' | 'scope' | 'sites'>('project');
	let adding = $state(false), publish = $state(false), addingError = $state(''), savingQuestion = $state(false);
	let extra = $state(untrack(() => newQuestion(lib.topics[0])));
	function startQuestion() {
		extra = newQuestion(lib.topics.find(t => t.id === pos.topic && !t.vendor) ?? lib.topics[0]);
		publish = false; addingError = ''; adding = true;
	}
	async function addQuestion() {
		savingQuestion = true;
		try { await session.addQuestion($state.snapshot(extra), publish); }
		catch (e) { addingError = e instanceof Error ? e.message : 'Frage prüfen.'; savingQuestion = false; }
	}
	let reporting = $state(untrack(() => fields.status === 'closed'));
	async function showReports() {
		if (await session.flush()) reporting = true;
	}
	async function resume(issue?: Issue) {
		reporting = false;
		await tick();
		if (!issue) return;
		if (issue.question && ev.rows.some(r => r.context === issue.context && r.id === issue.question)) {
			await jump(issue.context + ':' + issue.question);
		} else if (data.objects[issue.context]) inventory(issue.context);
		else { leaveInventory(); overview = true; }
	}
	let open = $state(false), notes = $state(false);
	let search = $state(''), filter = $state('');
	let content = $state<HTMLDivElement>();
	let infra = $state(untrack(() => !!pos.inventory)), gallery = $state(false), target = $state('project');
	const selected = $derived(pos.context === 'all' ? 'project' : pos.context);
	function inventory(context: string) {
		infra = true; overview = false; notes = false;
		session.fields({ position: { ...pos, inventory: true, context, topic: '', question: '' } });
	}
	function leaveInventory() {
		if (infra) session.fields({ position: { ...pos, inventory: false } });
		infra = false;
	}
	function showPhotos(key: string) { target = key; gallery = true; }
	let overview = $state(false), editingTask = $state(false);
	let task = $state.raw<Task | null>(null), taskId = $state('');
	const waiting = $derived(ev.rows.filter(r => r.pending).length);
	const openFindings = $derived(ev.entries.filter(e => e.type === 'raise_finding' &&
		['open', 'investigating'].includes(data.reviews[e.id]?.status ?? 'open')).length);

	function editTask(initial: Task, key?: string) {
		task = initial;
		taskId = key ?? newId();
		editingTask = true;
	}
	function toggleAdvisor() {
		notes = false;
		overview = false;
		ui.detailsOpen = !ui.detailsOpen;
		saveUi();
	}
	async function jump(key: string) {
		const [context, id] = key.split(':');
		move({ context, view: qs[id].phase, question: id });
		await tick();
		const element = content?.querySelector<HTMLElement>('[data-answer="' + key + '"]');
		element?.querySelector<HTMLElement>('input,textarea,select,button')?.focus({ preventScroll: true });
		element?.scrollIntoView({ block: 'start' });
	}
	const query = $derived(search.trim().toLowerCase());
	let editing = $state('');
	const rows = $derived.by(() => {
		if (filter) return ev.rows;
		if (query) return [...ev.rows, ...ev.shared.filter(r => qs[r.id].scope === 'site' && Object.keys(data.sites).length)];
		const list = pos.context === 'project' ? ev.shared : ev.rows.filter(r => pos.context === 'all' || r.context === pos.context);
		return list.filter(r => pos.view === 'all' || qs[r.id].phase === pos.view);
	});
	const groups = $derived.by(() => {
		const result: Record<string, { total: number; done: number }> = {};
		for (const r of rows) {
			const topic = qs[r.id].topic;
			const group = result[topic] ?? { total: 0, done: 0 };
			group.total++;
			if (r.done) group.done++;
			result[topic] = group;
		}
		return Object.entries(result);
	});
	const activeTopic = $derived(groups.some(([id]) => id === pos.topic) ? pos.topic : '');
	const matches = $derived(rows.filter(r => {
		const q = qs[r.id];
		if (!query && !filter) return !activeTopic || q.topic === activeTopic;
		// Autosave must not remove the focused question from filtered results.
		if (editing === r.context + ':' + r.id) return true;
		const a = data.answers[r.source + ':' + r.id];
		if (filter === 'open' && r.done || filter === 'required' && (!r.required || r.done) ||
			filter === 'later' && !a?.later || filter === 'clarify' && !['unknown', 'clarify'].includes(a?.state)) return false;
		if (!query) return true;
		const choices = q.answer.choices?.filter(c => Array.isArray(a?.value) ? (a.value as string[]).includes(c.id) : c.id === a?.value);
		return [q.title, topics[q.topic], label(data, r.context), a?.comment, JSON.stringify(a?.value ?? ''), choices?.map(c => c.label).join(' ')].join(' ').toLowerCase().includes(query);
	}));
	const noteMatch = $derived(query && fields.notes.toLowerCase().includes(query));
	const projectMatch = $derived(query && [fields.name, fields.customer, fields.contacts, fields.goals, fields.constraints].some(s => s.toLowerCase().includes(query)));

	function settings(name: typeof panel) {
		panel = name;
		open = true;
	}
	function move(update: Partial<Position>) {
		infra = false;
		overview = false;
		filter = search = '';
		session.fields({ position: { ...pos, inventory: false, topic: '', question: '', ...update } });
		if (content) content.scrollTop = 0;
	}
	function location(e: FocusEvent) {
		const row = (e.target as HTMLElement).closest<HTMLElement>('[data-question]');
		editing = row?.dataset.answer ?? '';
		const key = row?.dataset.question;
		if (key && key !== pos.question && !query && !filter) session.fields({ position: { ...pos, question: key } });
	}
	function shortcuts(e: KeyboardEvent) {
		if (reporting || adding || open || editingTask || gallery || infra) return;
		if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
			e.preventDefault();
			void session.flush();
		}
		if (!content || overview || !e.altKey || !['ArrowDown', 'ArrowUp'].includes(e.key)) return;
		e.preventDefault();
		const elements = [...content.querySelectorAll<HTMLElement>('[data-question]')];
		const current = elements.findIndex(el => el.contains(document.activeElement));
		const next = elements[Math.max(0, current + (e.key === 'ArrowDown' ? 1 : -1))];
		next?.querySelector<HTMLElement>('input,textarea,select,button')?.focus();
		next?.scrollIntoView({ block: 'start' });
	}
	const fieldNames: Record<string, string> = {
		name: 'Projektname', customer: 'Kunde', contacts: 'Kontaktpersonen', goals: 'Ziele',
		constraints: 'Rahmenbedingungen', notes: 'Notizen', appointment: 'Termin', status: 'Status', scope: 'Umfang'
	};
	function display(value: unknown, key: string) {
		if (value === null) return 'Kein eigener Wert';
		if (key === 'status') return states[value as keyof typeof states];
		if (typeof value === 'string') return value || 'Leer';
		if (!key.includes(':')) return JSON.stringify(value);
		const q = qs[key.split(':')[1]];
		const a = value as Answer;
		const spec = q.answer;
		const statesByAnswer = { unanswered: 'Offen', unknown: 'Unbekannt', clarify: 'Abklären', na: 'Nicht zutreffend', answered: '' };
		function format(v: unknown): string {
			if (Array.isArray(v)) return v.map(format).join(' · ');
			if (typeof v === 'boolean') return v ? 'Ja' : 'Nein';
			if (typeof v === 'string') {
				if (spec.type === 'object_reference') return data.objects[v]?.name ?? v;
				if (spec.type === 'document_request') return v === 'available' ? 'Vorhanden' : 'Ausstehend';
				return spec.choices?.find(c => c.id === v)?.label ?? v;
			}
			if (v && typeof v === 'object') return Object.entries(v).map(([k, x]) =>
				(spec.columns?.find(c => c.id === k)?.label ?? k) + ' ' + format(x)).join(', ');
			return typeof v === 'number' ? String(v) : '';
		}
		return [statesByAnswer[a.state], format(a.value), a.comment, a.later ? 'Später' : '',
		lib.metadata.origins[a.origin], ({ must: 'Muss', should: 'Soll', optional: 'Optional' } as Record<string, string>)[a.priority],
		disclosures[a.visibility ?? q.visibility]].filter(Boolean).join(' · ');
	}
	beforeNavigate(({ cancel, to, willUnload }) => {
		if (!session.pending) return;
		cancel();
		if (!willUnload && to) void session.flush().then(ok => { if (ok) void goto(to.url); });
	});
	onMount(() => {
		if (!infra && pos.question) content?.querySelector('[data-question="' + pos.question + '"]')?.scrollIntoView({ block: 'start' });
	});
</script>

<svelte:window onkeydown={shortcuts}/>
{#if reporting}
	<Completion {session} {resume}/>
{:else}
<PageHeader>
	{#snippet crumbs()}
		<a href="/m/survey">Bestandesaufnahme</a><Icon name="chevron-right"/><b>{fields.customer} · {fields.name}</b>
	{/snippet}
	{#snippet actions()}
		<button class="btn savestate survey-saved" title="Jetzt speichern · Ctrl+S" onclick={()=>void session.flush()}>
			{#if session.error}<span class="down">Nicht gespeichert</span>
			{:else if session.pending}Wird gespeichert …
			{:else}<Icon name="check"/>Gespeichert{/if}
		</button>
		<button class="btn out" onclick={()=>settings('project')}>Projekt</button>
		<button class="btn out" onclick={()=>settings('scope')}><Icon name="settings"/>Umfang</button>
		<button class="btn out" class:sel={notes} aria-pressed={notes} onclick={()=>{leaveInventory();overview=false;notes=!notes;}}>Notizen</button>
		<button class="btn out" class:sel={ui.detailsOpen&&!notes&&!overview&&!infra} aria-pressed={ui.detailsOpen&&!notes&&!overview&&!infra}
			onclick={()=>{if(infra||notes||overview){leaveInventory();notes=false;overview=false;ui.detailsOpen=true;saveUi();}else toggleAdvisor();}}>Fachberater{openFindings?' · '+openFindings:''}</button>
        <button class="btn pri" onclick={()=>void showReports()}>Abschluss & Berichte</button>
    {/snippet}
</PageHeader>
{#if session.notice}
	<div role="status" class="survey-alert">{session.notice} <button class="btn out" onclick={()=>session.notice=''}>Schliessen</button></div>
{/if}
{#if session.error}
	<div role="alert" class="survey-alert">
		<div class="survey-line"><b>{session.error}</b>
			{#if session.conflict}
				<button class="btn out" onclick={()=>void session.compare()}>Änderungen vergleichen</button>
			{:else}<button class="btn out" onclick={()=>void session.flush()}>Erneut speichern</button>{/if}
		</div>
		{#if session.remote && session.remote.generation!==session.generation}
			<p>Die Sicherung wurde wiederhergestellt. Lokale Änderungen gehören zum vorherigen Stand.</p>
			<button class="btn out" onclick={()=>session.resolve(false)}>Neu laden und lokale Änderungen verwerfen</button>
		{:else if session.remote?.data.fields.status==='closed'}
			<p>Die Aufnahme wurde in einem anderen Tab abgeschlossen. Lokale Änderungen sind noch nicht gespeichert.</p>
			<button class="btn out" onclick={()=>session.resolve(false)}>Abschluss laden und lokale Änderungen verwerfen</button>
		{:else if session.remote}
			{#each session.differences() as item (item.group+item.key)}
				{@const [context,question]=item.key.split(':')}
				<p><b>{question?label(data,context)+' · '+qs[question].title:fieldNames[item.key]??label(data,item.key)}</b></p>
				<p>Eigene Eingabe · {display(item.local,item.key)}</p><p>Gespeichert · {display(item.remote,item.key)}</p>
			{:else}<p>Die Änderungen betreffen unterschiedliche Felder.</p>{/each}
			<p>Beim Übernehmen haben deine Eingaben für die gezeigten Felder Vorrang. Beim Laden werden alle lokalen Änderungen verworfen.</p>
			<div class="survey-line">
				<button class="btn pri" onclick={()=>session.resolve(true)}>Eigene Änderungen übernehmen</button>
				<button class="btn out" onclick={()=>session.resolve(false)}>Gespeicherten Stand laden</button>
			</div>
		{/if}
	</div>
{/if}
<div class="tbar survey-bar">
	{#each Object.entries(phases) as [key,name] (key)}
		<button class="vt" class:on={!infra&&!overview&&pos.view===key&&!query&&!filter} onclick={()=>move({view:key as Position['view']})}>{name}</button>
	{/each}
	<button class="vt" class:on={infra} onclick={()=>inventory(selected)}>Infrastruktur</button>
	<div class="spacer"></div>
	<button class="btn out" onclick={()=>showPhotos('project')}>Fotos · {Object.keys(data.photos).length}</button>
	{#if !infra}
		<input type="search" class="input" aria-label="Aufnahme durchsuchen" placeholder="Aufnahme durchsuchen" bind:value={search} oninput={()=>overview=false}/>
		<select class="input" aria-label="Fragen filtern" bind:value={filter} onchange={()=>overview=false}>
			<option value="">Kein Filter</option><option value="open">Unbeantwortet</option><option value="required">Pflicht offen</option>
			<option value="later">Später</option><option value="clarify">Zu klären</option>
		</select>
	{/if}
</div>
{#if infra}
	<Inventory {session} {selected} select={inventory} {showPhotos} {editTask} questions={(context:string)=>move({context,view:'all'})} advisor={()=>{leaveInventory();overview=true;}}/>
{:else}
	<div class="survey survey-work">
		<aside class="survey-rail">
			<div class="survey-line"><b>Gesamtfortschritt</b><span class="spacer"></span>{ev.done} / {ev.total}</div>
			<progress value={ev.done} max={ev.total||1}></progress>
			<div class="survey-line">
				<button onclick={()=>{overview=false;filter='required';}}>{ev.required} Pflicht offen</button>·
				<button onclick={()=>{overview=false;filter='later';}}>{ev.later} später</button>
			</div>
			<button class="btn out" class:sel={overview} onclick={()=>overview=!overview}>{overview?'Zur Erfassung':'Übersicht & Pendenzen'}</button>
			{#if waiting}<button class="btn out" onclick={()=>overview=true}>{waiting} zu bestätigen</button>{/if}
			<h2>Arbeitsbereich</h2>
			<select class="input" aria-label="Arbeitsbereich" value={pos.context} onchange={e=>{
				const context=e.currentTarget.value;
				move({context,view:context in data.objects||context==='all'?'all':pos.view});
			}}>
				<option value="project">Projektwerte</option>
				<option value="all">Gesamte Aufnahme</option>
				{#each Object.entries(data.sites) as [key,name] (key)}
					<optgroup label={name}>
						<option value={key}>{name}</option>
						{#each Object.entries(data.objects).filter(([,o])=>o.site===key) as [oid,obj] (oid)}
							<option value={oid}>{kinds[obj.kind]} · {obj.name}</option>
						{/each}
					</optgroup>
				{/each}
			</select>
			<button class="btn out" onclick={()=>settings('sites')}><Icon name="plus"/>Standorte & Objekte</button>
			<button class="btn out" onclick={startQuestion}>+ Eigene Frage</button>
   <h2>Themen</h2>
			{#if query||filter}
				<button class="btn out" onclick={()=>search=filter=''}>Zurück zur Auswahl</button>
			{:else}
				<button class="survey-topic" class:current={!activeTopic} onclick={()=>move({})}>Alle Themen<span>{rows.length}</span></button>
				{#each groups as [topic,count] (topic)}
					<button class="survey-topic" class:current={activeTopic===topic} onclick={()=>move({topic})}>{topics[topic]}<span>{count.done}/{count.total}</span></button>
				{/each}
			{/if}
			<p class="hint survey-keys">Alt + ↑ / ↓ · Frage wechseln<br/>Ctrl + S · Speichern</p>
		</aside>
		<div class="survey-list" hidden={overview} bind:this={content} onfocusin={location} onfocusout={e=>{if(!content?.contains(e.relatedTarget as Node))editing='';}}>
			<div class="survey-sheet">
				{#if query||filter}
					<div class="survey-summary">
						<b>Gesamte Aufnahme · {matches.length} Fragen</b>
						{#if projectMatch}<button class="btn out" onclick={()=>settings('project')}>Treffer in Projektangaben</button>{/if}
						{#if noteMatch}<button class="btn out" onclick={()=>notes=true}>Treffer in Notizen</button>{/if}
					</div>
				{:else if pos.context==='project' && pos.view!=='interview'}
					<p class="survey-summary s">Objektfragen erscheinen im jeweiligen Arbeitsbereich. Lege dafür unter «Standorte & Objekte» z. B. ein Rack an.</p>
				{/if}
				{#each matches as row (row.context+':'+row.id)}
					<Question {session} {showPhotos} {knowledge} {sources} {photoTargets} {lib} {row} {qs} {jump} {editTask} q={qs[row.id]} topic={topics[qs[row.id].topic]} context={row.context}/>
				{:else}
					<div class="survey-empty">
						<h3>Keine passenden Fragen</h3>
						<p>Prüfe Arbeitsbereich, Phase oder Umfang.</p>
						<button class="btn out" onclick={()=>move({context:'all',view:'all'})}>Gesamte Aufnahme anzeigen</button>
						<button class="btn out" onclick={()=>settings('scope')}>Umfang anpassen</button>
					</div>
				{/each}
			</div>
		</div>
		{#if overview || (ui.detailsOpen && !notes)}
			<Advisor {inventory} {session} {lib} {qs} {topics} {jump} {editTask} {overview} expand={()=>overview=true}
				close={()=>{if(overview)overview=false;else toggleAdvisor();}}/>
		{:else if notes}
			<aside class="survey-notes">
				<div class="survey-line"><b>Interne Notizen</b><div class="spacer"></div><button class="btn sq" aria-label="Notizen schliessen" onclick={()=>notes=false}>×</button></div>
				<textarea class="input" aria-label="Interne Notizen" placeholder="Fragen und Beobachtungen …" maxlength="32000" value={fields.notes} oninput={e=>session.fields({notes:e.currentTarget.value})}></textarea>
			</aside>
		{/if}
	</div>
{/if}
{#if gallery}<Gallery bind:open={gallery} {session} {target} {qs} {topics}/>{/if}
{#if open}<Settings bind:open {panel} {session} {lib}/>{/if}
{#if editingTask && task}
	<TaskEditor bind:open={editingTask} {session} initial={task} id={taskId} q={qs[task.question]} topic={task.question?topics[qs[task.question].topic]:'Infrastruktur'}/>
{/if}

{#if adding}
 <Dialog bind:open={adding} title="Eigene Frage" wide>
  <div class="survey survey-dialog">
   <div class="survey-form">
    <QuestionForm bind:q={extra} {lib} quick/>
    <label><input type="checkbox" bind:checked={publish}/> Auch in die persönliche Bibliothek aufnehmen</label>
    <small>Nur den Fragetext und die Definition übernehmen. Keine Kundendaten in den Fragetext schreiben.</small>
    {#if addingError}<p role="alert" class="down">{addingError}</p>{/if}
   </div>
  </div>
  {#snippet actions()}
   <button class="btn" disabled={savingQuestion} onclick={()=>adding=false}>Abbrechen</button>
   <button class="btn pri" disabled={savingQuestion||!extra.title.trim().endsWith('?')} onclick={()=>void addQuestion()}>Frage hinzufügen</button>
  {/snippet}
 </Dialog>
{/if}
{/if}
