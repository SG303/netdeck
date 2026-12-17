<script lang="ts">
	import {
		depths, label, owners, statuses, newTask, phases, type Question, type Library,
		type Row, type Task, type Entry, type Review
	} from './model';
	import type { Session } from './session.svelte';
	import Reasons from './Reasons.svelte';

	let { session, lib, qs, topics, jump, inventory, editTask, overview = false, expand, close }: {
		session: Session; lib: Library; qs: Record<string, Question>; topics: Record<string, string>;
		inventory: (id: string) => void; jump: (key: string) => void; editTask: (task: Task, id?: string) => void;
		overview?: boolean; expand: () => void; close: () => void;
	} = $props();
	const ev = $derived(session.evaluation);
	const data = $derived(session.data);
	const pos = $derived(data.fields.position);
	let includeDone = $state(false);
	let selected = $state('');
	let status = $state<Review['status']>('open');
	let reason = $state('');
	const tasks = $derived(Object.entries(data.tasks));
	const visibleTasks = $derived(tasks.filter(([, t]) => relevant(t.context, t.question) &&
		(includeDone || t.status === 'open' || t.status === 'investigating')));
	const findings = $derived(ev.entries.filter(e => e.type === 'raise_finding'));
	const conflicts = $derived(findings.filter(e => outstanding(e.id) && e.severity === 'conflict').length);
	const outstandingTasks = $derived(tasks.filter(([, t]) => t.status === 'open' || t.status === 'investigating'));
	const taskOwners = $derived(outstandingTasks.filter(([, t]) => t.owner === 'customer').length);
	const documents = $derived(ev.rows.filter(r => !r.done && !r.pending && qs[r.id].answer.type === 'document_request'));
	const pending = $derived(ev.rows.filter(r => r.pending));
	const followups = $derived(ev.rows.filter(r => !r.done && !r.pending && r.reasons.length &&
		qs[r.id].answer.type !== 'document_request'));
	const current = $derived(ev.entries.filter(e => {
		if (!overview && !inScope(e.context)) return false;
		if (!overview && e.reasons.length && !e.reasons.some(r => r.inputs.some(key => {
			const [ctx, qid] = key.split(':');
			return relevant(ctx, qid);
		}))) return false;
		if (e.type === 'suggest_task' && tasks.some(([, t]) => t.suggestion === e.id)) return false;
		return includeDone || outstanding(e.id);
	}));
	const proposals = $derived(current.filter((e): e is Extract<Entry, { type: 'activate_topic' | 'suggest_depth' }> => e.type === 'activate_topic' || e.type === 'suggest_depth'));
	const guidance = $derived(current.filter(e => e.type === 'show_guidance'));
	const suggestions = $derived(current.filter(e => e.type === 'suggest_task'));
	const notices = $derived(current.filter(e => e.type === 'raise_finding'));

	function inScope(context: string) {
		return pos.context === 'all' || pos.context === 'project' || context === 'project' ||
			pos.context === context || data.objects[context]?.site === pos.context;
	}
	function relevant(context: string, question: string) {
		if (overview) return true;
		return inScope(context) && (!question || !pos.topic || pos.topic === qs[question].topic);
	}
	function forContext(r: Row) {
		return relevant(r.context, r.id) || r.reasons.some(reason => reason.inputs.some(key => {
			const [ctx, qid] = key.split(':');
			return relevant(ctx, qid) && (pos.context === 'project' || pos.context === 'all' || ctx === pos.context);
		}));
	}
	function outstanding(id: string) {
		const s = data.reviews[id]?.status;
		return !s || s === 'open' || s === 'investigating';
	}
	function review(e: Entry) {
		selected = e.id;
		status = data.reviews[e.id]?.status ?? 'open';
		reason = data.reviews[e.id]?.reason ?? '';
	}
</script>

{#snippet info(entry:Entry)}
	<small>{label(data,entry.context)}</small>
	{#if entry.reasons.length}<Reasons {qs} {data} {jump} reasons={entry.reasons}/>{:else}<button class="survey-ref" onclick={()=>inventory(entry.context)}>Zur Infrastruktur</button>{/if}
{/snippet}
{#snippet dismiss(entry:Entry)}
	{#if data.reviews[entry.id]?.status==='dismissed'}
		<button class="btn out" onclick={()=>session.review(entry.id,'open')}>Wieder anzeigen</button>
	{:else}
		<button class="btn" onclick={()=>session.review(entry.id,'dismissed')}>Verwerfen</button>
	{/if}
{/snippet}
{#snippet links(title:string,items:Row[])}
	{@const list=items.filter(forContext)}
	{#if list.length}
		<h3>{title} · {list.length}</h3>
		{#each list as r (r.context+':'+r.id)}
			{@const key=r.context+':'+r.id}
			<div class="ad-item">
				<small>{label(data,r.context)} · {phases[qs[r.id].phase]}{r.required?' · Pflicht':''}</small>
				<button class="survey-ref" onclick={()=>jump(key)}>{qs[r.id].title}</button>
				{#if r.reasons.length}<Reasons {qs} {data} {jump} reasons={r.reasons}/>{/if}
				{#if qs[r.id].answer.type==='document_request'}
					{@const linked=outstandingTasks.find(([,t])=>t.context===r.context&&t.question===r.id)}
					{#if linked}
						<button class="btn out" onclick={()=>editTask(linked[1],linked[0])}>Pendenz bearbeiten</button>
					{:else}
						<button class="btn out" onclick={()=>editTask({...newTask(key,qs[r.id].title),owner:'customer'})}>Pendenz anlegen</button>
					{/if}
				{/if}
			</div>
		{/each}
	{/if}
{/snippet}

<div class="survey-advisor" class:wide={overview}>
	<div class="ad-head">
		<div class="survey-line">
			<strong>{overview?'Übersicht':'Fachberater'}</strong>
			<div class="spacer"></div>
			{#if !overview}<button class="btn out" onclick={expand}>Übersicht</button>{/if}
			<button class="btn sq" aria-label={overview?'Zurück zur Erfassung':'Fachberater schliessen'} onclick={close}>×</button>
		</div>
		{#if overview}
			<p>{ev.done} von {ev.total} beantwortet · {ev.required} Pflichtfragen offen · {conflicts} {conflicts===1?'offener Konflikt':'offene Konflikte'} · {documents.length} {documents.length===1?'fehlender Nachweis':'fehlende Nachweise'}</p>
			{#if Object.keys(data.objects).length}
				<p>{ev.sizing.equipment} Geräte · {ev.sizing.links} Verbindungen · {Object.values(ev.sizing.racks).flatMap(r=>r.metrics).filter(m=>m.delta===null).length} offene Kapazitätsprüfungen</p>
			{/if}
			<p class="s">{outstandingTasks.length} {outstandingTasks.length===1?'offene Pendenz':'offene Pendenzen'} · {taskOwners} beim Kunden</p>
		{:else}
			<small>{pos.context==='all'||pos.context==='project'?'Gesamte Aufnahme':label(data,pos.context)}{pos.topic?' · '+topics[pos.topic]:''}</small>
		{/if}
		<label><input type="checkbox" bind:checked={includeDone}/> Bearbeitete anzeigen</label>
	</div>
	<div class="ad-body">
	{#if !current.length && !visibleTasks.length && ![...pending,...documents,...followups].some(forContext)}
		<p class="s">Aktuell keine offenen Hinweise. Passende Folgefragen erscheinen beim Erfassen.</p>
	{/if}

	{#if notices.length}<h3>Befunde · {notices.length}</h3>{/if}
	{#each notices as e (e.id)}
		{@const reviewState=data.reviews[e.id]}
		<div class="ad-item">
			<b class:down={e.severity==='conflict'} class:warn={e.severity==='warning'}>{e.severity==='conflict'?'Konflikt':'Warnung'}</b>
			<p>{e.message}</p><p class="s">{e.next}</p>
			{@render info(e)}
			{#if selected===e.id}
				<label>Bewertung<select class="input" bind:value={status}>
					{#each Object.entries(statuses) as [key,name] (key)}<option value={key}>{name}</option>{/each}
				</select></label>
				<label>Begründung · intern<textarea class="input" bind:value={reason} maxlength="32000"></textarea></label>
				<div class="survey-line">
					<button class="btn pri" disabled={status==='accepted' && e.severity==='conflict' && !reason.trim()}
						onclick={()=>{session.review(e.id,status,reason);selected='';}}>Bewertung speichern</button>
					<button class="btn" onclick={()=>selected=''}>Abbrechen</button>
				</div>
			{:else}
				{#if reviewState?.reason}<p>{reviewState.reason}</p>{/if}
				<button class="btn out" onclick={()=>review(e)}>{reviewState && reviewState.status!=='dismissed'?statuses[reviewState.status]:'Offen'} · Bewerten</button>
			{/if}
		</div>
	{/each}
	{@render links('Antwort bestätigen',pending)}
	{#if proposals.length}<h3>Umfang · {proposals.length}</h3>{/if}
	{#each proposals as e (e.id)}
		<div class="ad-item">
			<b>{topics[e.target]}{e.target_depth?' · '+depths[e.target_depth]:''}</b>
			{@render info(e)}
			{#if data.reviews[e.id]?.status==='accepted'}
				<button class="btn out" onclick={()=>session.review(e.id,'open')}>Aktivierung aufheben</button>
			{:else}
				<button class="btn out" onclick={()=>session.review(e.id,'accepted')}>{e.type==='suggest_depth'?'Vertiefen':'Thema aktivieren'}</button>
				{@render dismiss(e)}
			{/if}
		</div>
	{/each}

	{#if guidance.length}<h3>Empfehlungen · {guidance.length}</h3>{/if}
	{#each guidance as e (e.id)}
		{@const hint=lib.knowledge.find(k=>k.id===e.target)}
		<div class="ad-item">
			<b>{hint?.title}</b><p>{hint?.text}</p>
			{@render info(e)}
			{@render dismiss(e)}
		</div>
	{/each}
	{#if suggestions.length}<h3>Vorgeschlagene Pendenzen · {suggestions.length}</h3>{/if}
	{#each suggestions as e (e.id)}
		<div class="ad-item">
			<b>{e.title}</b>
			{@render info(e)}
			<button class="btn out" onclick={()=>editTask(newTask(e.reasons[0].inputs[0],e.title,e.id))}>Übernehmen …</button>
			{@render dismiss(e)}
		</div>
	{/each}

	{#if visibleTasks.length}<h3>Pendenzen · {visibleTasks.length}</h3>{/if}
	{#each visibleTasks as [key,t] (key)}
		<div class="ad-item">
			<small>{label(data,t.context)} · {t.question?topics[qs[t.question].topic]:'Infrastruktur'}</small>
			<b>{t.description}</b>
			<p class="s">{owners[t.owner]}{t.contact?' · '+t.contact:''} · {statuses[t.status]}{t.due?' · '+t.due.split('-').reverse().join('.'):''}{t.priority==='high'?' · Hohe Priorität':''}</p>
			<button class="btn out" onclick={()=>editTask(t,key)}>Bearbeiten</button>
			{#if !t.question}
				<button class="btn" onclick={()=>inventory(t.context)}>Zum Objekt</button>
			{:else if ev.rows.some(r=>r.id===t.question&&r.context===t.context)||ev.shared.some(r=>r.id===t.question&&r.context===t.context)}
				<button class="btn" onclick={()=>jump(t.context+':'+t.question)}>Zur Frage</button>
			{:else}<small>Frage aktuell inaktiv</small>{/if}
		</div>
	{/each}
	{@render links('Fehlende Nachweise',documents)}
	{@render links('Offene Folgefragen',followups)}
	</div>
</div>
