<script lang="ts">
	import Dialog from '#lib/components/Dialog.svelte';
	import { kinds, statuses, label, newId, newTask, toggle, type Item, type Task } from './model';
	import { actions, blank, canContain, duplicate, equipment, parent, physicalKinds, split, supplies, tree } from './inventory';
	import type { Session } from './session.svelte';
	import Capacity from './Capacity.svelte';
	import ItemForm from './ItemForm.svelte';
	import Planning from './Planning.svelte';

	let { session, selected, select, showPhotos, questions, advisor, editTask }: {
		session: Session; selected: string; select: (id: string) => void; showPhotos: (key: string) => void;
		questions: (id: string) => void; advisor: () => void; editTask: (task: Task, id?: string) => void
	} = $props();
	const data = $derived(session.data);
	const size = $derived(session.evaluation.sizing);
	const children = $derived(tree(data));
	const item = $derived(data.objects[selected]);
	const site = $derived(item?.site ?? selected);
	const root = $derived(selected === 'project');
	const target = $derived(root ? 'project' : (item ? 'object:' : 'site:') + selected);
	const contents = $derived(root ? Object.keys(data.sites) : children[selected] ?? []);
	const kindsAllowed = $derived(physicalKinds.filter(k => !item || canContain(item.kind, k)));
	const findings = $derived(session.evaluation.entries.filter(e => e.type === 'raise_finding' && !e.reasons.length &&
		(root || e.context === selected || data.objects[e.context]?.site === selected)));
	const linked = $derived(Object.entries(data.tasks).filter(([, t]) => t.context === selected && !t.question));
	const racks = $derived(Object.entries(size.racks).filter(([id]) => data.objects[id] && (root || data.objects[id].site === selected)));
	let removing = $state(false);
	const answerKeys = $derived(Object.keys(data.answers).filter(k => k.startsWith(selected + ':')));
	const taskKeys = $derived(Object.keys(data.tasks).filter(k => data.tasks[k].context === selected));
	const attached = $derived(!root && (
		contents.length > 0 ||
		Object.entries(data.answers).some(([k, a]) => !answerKeys.includes(k) && a.value === selected && session.library.questions.some(q => q.id === k.split(':')[1] && q.answer.type === 'object_reference')) ||
		Object.values(data.photos).some(p => p.target === target || p.target.startsWith('question:' + selected + ':')) ||
		Object.values(data.objects).some(o => o.fibers.includes(selected) || o.details.a === selected || o.details.b === selected)
	));
	function remove() {
		if (attached || session.uploading || root) return;
		const next = item ? parent(item) : 'project';
		const objects = { ...data.objects }, sites = { ...data.sites };
		delete objects[selected];
		delete sites[selected];
		const answers = { ...data.answers }, tasks = { ...data.tasks };
		for (const key of answerKeys) delete answers[key];
		for (const key of taskKeys) delete tasks[key];
		session.edit({ sites, objects, answers, tasks });
		removing = false;
		choose(next);
	}
	let collapsed = $state<string[]>([]), search = $state('');
	let editing = $state(false), planning = $state(false), location = $state(false), splitting = $state(false);
	let draft = $state.raw<Item>(), key = $state(''), name = $state(''), part = $state(1);
	const matches = $derived(Object.keys(data.objects).filter(id => [label(data, id), kinds[data.objects[id].kind], ...Object.values(data.objects[id].details).filter(v => typeof v === 'string')].join(' ').toLowerCase().includes(search.toLowerCase().trim())));
	function choose(id: string) {
		search = '';
		select(id);
	}
	function add(kind: Item['kind']) {
		key = newId();
		draft = blank(site, kind, selected, data.objects);
		editing = true;
	}
	function save(obj: Item) {
		session.edit({ objects: { ...data.objects, [key]: obj } });
		collapsed = collapsed.filter(k => k !== parent(obj));
		choose(key);
	}
	function copy() {
		const { objects, sites, next } = duplicate(data, selected);
		session.edit({ objects, sites });
		choose(next);
	}
	function divide() {
		const { objects, answers, next } = split(data, selected, part, session.evaluation.rows);
		session.edit({ objects, answers });
		splitting = false;
		choose(next);
	}
	function addSite(e: SubmitEvent) {
		e.preventDefault();
		if (!name.trim()) return;
		const id = newId();
		session.edit({ sites: { ...data.sites, [id]: name.trim() } });
		location = false;
		name = '';
		choose(id);
	}
	function title(id: string) { return data.objects[id]?.name ?? data.sites[id] ?? data.fields.name; }
	function endpoint(id: unknown) { return typeof id === 'string' ? label(data, id) : 'Offen'; }
</script>

{#snippet branch(id:string,level:number)}
	{@const nested=children[id]?.length}
	<div class="node" style:padding-left={level*12+'px'} class:current={selected===id}>
		{#if nested}
			<button aria-label={'Unterobjekte von '+title(id)} aria-expanded={!collapsed.includes(id)} onclick={()=>collapsed=toggle(collapsed,id)}>{collapsed.includes(id)?'▸':'▾'}</button>
		{:else}<span>·</span>{/if}
		<button title={title(id)} onclick={()=>choose(id)}>{title(id)}</button>
	</div>
	{#if nested&&!collapsed.includes(id)}
		{#each children[id] as child (child)}{@render branch(child,level+1)}{/each}
	{/if}
{/snippet}

<div class="survey survey-work physical">
	<aside class="survey-rail">
		<button class="survey-topic" class:current={root} onclick={()=>choose('project')}>Projektübersicht<span>{Object.keys(data.sites).length}</span></button>
		<button class="btn out" onclick={()=>location=true}>+ Standort</button>
		<input class="input" type="search" placeholder="Bestand durchsuchen" aria-label="Bestand durchsuchen" bind:value={search}/>
		{#if search}
			{#each matches as id (id)}
				<button class="survey-topic" onclick={()=>choose(id)}>{label(data,id)}</button>
			{:else}<p>Keine Treffer</p>{/each}
		{:else}
			{#each Object.keys(data.sites) as id (id)}{@render branch(id,0)}{/each}
		{/if}
	</aside>
	<div class="survey-list">
		{#key selected}
			<div class="middle">
				{#if item}<button class="back" onclick={()=>choose(parent(item))}>‹ {title(parent(item))}</button>{/if}
				<div class="survey-line">
					<h2>{title(selected)}</h2>
					{#if item}<small>{kinds[item.kind]}{item.quantity>1?' · '+item.quantity+' Stück':''}</small>{/if}
					<div class="spacer"></div>
					{#if item}<button class="btn pri" onclick={()=>{key=selected;draft=item;editing=true;}}>Bearbeiten</button>{/if}
					{#if !root}<button class="btn out" title="Kopie ohne Fotos, Seriennummern, Pendenzen und Antworten" onclick={copy}>Duplizieren</button>{/if}
					{#if item?.quantity>1&&equipment.includes(item.kind)}
						<button class="btn out" onclick={()=>{part=1;splitting=true;}}>Gruppe aufteilen</button>
					{/if}
				</div>
				{#if root}
					<p>{Object.keys(data.sites).length} Standorte · {racks.length} Racks · {size.equipment} Geräte · {size.links} Verbindungen</p>
					{#if !contents.length}
						<div class="survey-empty">
							<h3>Wo beginnt die Aufnahme?</h3>
							<p>Lege einen Standort an. Racks und Geräte lassen sich direkt oder über Gebäude, Stockwerk und Raum erfassen.</p>
							<button class="btn pri" onclick={()=>location=true}>Ersten Standort anlegen</button>
						</div>
					{/if}
				{:else if kindsAllowed.length}
					<div class="survey-line add">
						{#each kindsAllowed as kind (kind)}<button class="btn out" onclick={()=>add(kind)}>+ {kinds[kind]}</button>{/each}
					</div>
				{/if}
				{#if contents.length}
					<div class="scroll">
						<table>
							<thead><tr><th>{root?'Standort':'Bezeichnung'}</th><th>Typ</th><th>Anzahl</th><th>Vorgehen</th></tr></thead>
							<tbody>
							{#each contents as id (id)}
								{@const child=data.objects[id]}
								<tr>
									<td><button onclick={()=>choose(id)}>{title(id)}</button></td>
									<td>{child?kinds[child.kind]:'Standort'}</td>
									<td>{child?.quantity??(children[id]?.length??0)}</td>
									<td>{child&&(equipment.includes(child.kind)||child.kind==='link')?actions[String(child.details.action??'open')]:'–'}</td>
								</tr>
							{/each}
							</tbody>
						</table>
					</div>
				{/if}
				{#if size.racks[selected]}
					<Capacity {session} rack={size.racks[selected]} id={selected}/>
				{:else if item}
					{@const d=item.details}
					{#if item.kind==='link'}
						<h3>Verbindung</h3>
						{#each ['a','b'] as side (side)}
							<p>{side.toUpperCase()} · {endpoint(d[side])} · {d['port_'+side]??'Port offen'} · {d['connector_'+side]??'Stecker offen'} · {d['optic_'+side]??'Optik offen'}</p>
						{/each}
						<p>{d.media??'Medium offen'} · {d.speed??'Geschwindigkeit offen'} · {d.length??'–'} m</p>
						<p>{d.fibers??item.quantity} {d.fibers!=null?'Fasern':'Verbindungen'} · {d.used??'–'} belegt · {d.reserved??'–'} reserviert ·
							{d.used==null||d.reserved==null?'–':Number(d.fibers??item.quantity)-Number(d.used)-Number(d.reserved)} frei</p>
						<p>Redundanzgruppe · {d.redundant??'–'} &nbsp; Trasse · {d.path??'–'}</p>
					{:else if equipment.includes(item.kind)}
						<h3>Gerätedaten</h3>
						<p>{[d.manufacturer,d.model,d.serial,d.software].filter(Boolean).join(' · ')||'Noch keine Modellangaben'} · {actions[String(d.action??'open')]}</p>
						{#if item.kind==='switch'}
							<p>{d.ports!=null?Number(d.ports)*item.quantity:'–'} Access-Ports · {d.used!=null?Number(d.used)*item.quantity:'–'} belegt · {d.budget!=null?Number(d.budget)*item.quantity:'–'} W PoE-Budget</p>
						{/if}
						{#if item.rack}<button class="back" onclick={()=>choose(item.rack!)}>Kapazitäten von {title(item.rack)} ansehen</button>{/if}
					{/if}
				{:else if racks.length}
					<h3>Bedarf je Rack</h3>
					<div class="scroll">
						<table>
							<thead><tr><th>Rack</th><th>Ports</th><th>PoE (W)</th><th>HE</th><th>Strom (W)</th><th>Uplinks</th></tr></thead>
							<tbody>
								{#each racks as [id,rack] (id)}
									<tr><td><button onclick={()=>choose(id)}>{label(data,id)}</button></td>
									{#each rack.metrics as m (m.key)}
										<td class:down={m.delta!==null&&m.delta<0}>{m.needed??'Offen'}</td>
									{/each}</tr>
								{/each}
							</tbody>
						</table>
					</div>
				{/if}
				{#if item?.details.notes}<h3>Interne Notizen</h3><p>{item.details.notes}</p>{/if}
				{#if root&&size.links}
					<h3>Optiken pro Verbindungsende</h3>
					{#each size.optics as o (o.type+':'+o.supply)}<p>{o.count} × {o.type} · {supplies[o.supply]}</p>{/each}
					{#each size.gaps as gap (gap.context+gap.side)}
						<button class="back" onclick={()=>choose(gap.context)}>{title(gap.context)} · Ende {gap.side.toUpperCase()} oder Optik offen</button>
					{/each}
				{/if}
			</div>
		{/key}
	</div>
	<aside class="survey-advisor detail">
		<div class="ad-body">
			<h3>Arbeitsbereich</h3>
			<button class="btn out" onclick={()=>showPhotos(target)}>Fotos · {Object.values(data.photos).filter(p=>p.target===target).length}</button>
			{#if !root}
				<button class="btn out" onclick={()=>questions(selected)}>Zu den Fragen</button>
				{#if item}<button class="btn out" onclick={()=>editTask(newTask(selected+':'))}>+ Pendenz</button>{/if}
			{/if}
			{#each linked as [id,t] (id)}<button class="back" onclick={()=>editTask(t,id)}>{t.description}</button>{/each}
			<h3>Gesamtes Projekt</h3>
			{#each [['NAC-Endgeräte',size.nac],['Verwaltete Geräte',size.managed],['Lizenzen',size.licenses]] as [title,n] (title)}
				<div class="survey-line">{title}<span class="spacer"></span><b>{n??'Offen'}</b></div>
			{/each}
			<small>Wachstum · {data.fields.plan.growth} %</small>
			<small>Reserve · {data.fields.plan.margins.ports} % Ports · {data.fields.plan.margins.poe} % PoE · {data.fields.plan.margins.space} % HE</small>
			<button class="btn out" onclick={()=>planning=true}>Planungsgrundlagen</button>
			<h3>Fachberater</h3>
			{#each findings as f (f.id)}
				{#if f.type==='raise_finding'}
					<div class="ad-item">
						<button class="back" onclick={()=>choose(f.context)}>{label(data,f.context)}</button>
						<p>{f.message}</p><small>{f.next}</small>
						{#if data.reviews[f.id]}<small>{statuses[data.reviews[f.id].status as keyof typeof statuses]}</small>{/if}
					</div>
				{/if}
			{:else}<p>Keine bestätigten Engpässe. Offene Werte bleiben ungeprüft.</p>{/each}
			<button class="btn out" onclick={advisor}>Übersicht & Pendenzen</button>
			{#if !root}
				<h3>Eintrag entfernen</h3>
				{#if attached}
					<small>Dieser Eintrag hat Unterobjekte oder Verknüpfungen mit Raumverweisen, Fotos oder Verbindungen.</small>
				{:else}
					<button class="btn out" disabled={session.uploading} onclick={()=>removing=true}>Eintrag löschen …</button>
				{/if}
			{/if}
		</div>
	</aside>
</div>
{#if editing&&draft}<ItemForm bind:open={editing} initial={draft} {data} {save}/>{/if}
{#if planning}<Planning bind:open={planning} {session}/>{/if}
{#if location}
	<Dialog bind:open={location} title="Neuer Standort">
		<form class="survey" onsubmit={addSite} id="survey-site">
			<label>Standortname<input class="input" required maxlength="180" bind:value={name}/></label>
		</form>
		{#snippet actions()}
			<button class="btn" onclick={()=>location=false}>Abbrechen</button>
			<button class="btn pri" type="submit" form="survey-site" disabled={!name.trim()}>Anlegen</button>
		{/snippet}
	</Dialog>
{/if}
{#if removing}
	<Dialog bind:open={removing} title="Eintrag löschen?">
		«{title(selected)}» aus der Aufnahme entfernen?
		{#if answerKeys.length || taskKeys.length}
			<p>Mitgelöscht werden {answerKeys.length} Antworten (auch ausgeblendete) und {taskKeys.length} {taskKeys.length===1?'Pendenz':'Pendenzen'}. Frühere Abschlüsse bleiben erhalten.</p>
		{/if}
		{#snippet actions()}
			<button class="btn" onclick={()=>removing=false}>Abbrechen</button>
			<button class="btn danger" onclick={remove}>Löschen</button>
		{/snippet}
	</Dialog>
{/if}
{#if splitting}
	<Dialog bind:open={splitting} title="Gruppe aufteilen">
		<form class="survey" id="survey-split" onsubmit={e=>{e.preventDefault();divide();}}>
			<p>{item.quantity} × {item.name} · Verbindungen und Fotos bleiben bei der bisherigen Gruppe.</p>
			<label>Abzutrennende Anzahl<input type="number" class="input" required min="1" max={item.quantity-1} bind:value={part}/></label>
		</form>
		{#snippet actions()}
			<button class="btn" onclick={()=>splitting=false}>Abbrechen</button>
			<button class="btn pri" form="survey-split" type="submit">Aufteilen</button>
		{/snippet}
	</Dialog>
{/if}

<style>
	.physical { overflow-wrap:anywhere }
	.node { display:flex; align-items:center; border-radius:5px }
	.node button:last-child { flex:1; padding:7px 4px; white-space:nowrap; text-overflow:ellipsis; overflow:hidden; text-align:left }
	.node :first-child { width:18px; text-align:center; color:var(--soft) }
	.node:hover,tr:hover { background:var(--hover) }
	.node.current { background:color-mix(in srgb,var(--accent) 10%,transparent); color:var(--accent) }
	.survey-rail .input { margin:16px 0 8px }
	.middle { max-width:960px; margin:auto; padding:24px 28px 64px }
	.middle h2 { color:var(--ink); font-size:15px; margin:0; text-transform:none; letter-spacing:normal }
	.middle :global(h3) { font-size:14px; margin:26px 0 8px }
	.back,td button { text-align:left; color:var(--accent); padding-block:5px }
	.back { display:block }
	.add { margin:18px 0 }
	.scroll { overflow:auto }
	table { width:100%; border-collapse:collapse; text-align:left }
	th,td { padding:10px; border-bottom:1px solid var(--line) }
	th { color:var(--soft); font-size:12px; font-weight:500 }
	.detail .btn { margin:8px 3px 0 0 }
	.detail .survey-line { margin-bottom:8px }
	@media(max-width:1050px){.middle {padding:16px}.physical { overflow:auto;display:grid;grid-template-columns:200px minmax(430px,1fr);grid-template-rows:auto 1fr }.survey-rail {grid-row:span 2}.detail {width:100%;border-left:0}.survey-list,.ad-body {overflow:visible}}
</style>
