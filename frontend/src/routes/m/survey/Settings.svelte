<script lang="ts">
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { untrack } from 'svelte';
	import Dialog from '#lib/components/Dialog.svelte';
	import { states, depths, kinds, newId, toggle, type Library, type Item, type Depth } from './model';
	import type { Session } from './session.svelte';

	let { open = $bindable(), panel, session, lib }: {
		open: boolean; panel: 'project' | 'scope' | 'sites'; session: Session; lib: Library;
	} = $props();
	const titles = $derived({ project: tr.survey.projectDetails, scope: tr.survey.adjustScope, sites: tr.survey.sitesObjects });
	const draft = $state(untrack(() => {
		const { fields, sites, objects } = session.data;
		return structuredClone({ fields, sites, objects });
	}));
	const fields = draft.fields;
	const scope = fields.scope;
	const template = $derived(lib.templates.find(t => t.id === fields.template)!);
	let tab = $state('topics'), search = $state('');
	let site = $state(Object.keys(draft.sites)[0] ?? ''), location = $state(''), object = $state('');
	let kind = $state<Item['kind']>('rack');
	const matches = $derived(lib.questions.filter(q => [q.title, q.id, lib.topics.find(t => t.id === q.topic)?.title].join(' ').toLowerCase().includes(search.trim().toLowerCase())));
	const valid = $derived(fields.name.trim() && fields.customer.trim() && Object.values(draft.sites).every(v => v.trim()) && Object.values(draft.objects).every(v => v.name.trim()));

	function addSite() {
		if (!location.trim()) return;
		site = newId();
		draft.sites[site] = location.trim();
		location = '';
	}
	function addObject() {
		if (!object.trim() || !site) return;
		draft.objects[newId()] = { name: object.trim(), details: {}, quantity: 1, parent: null, rack: null, fibers: [], kind, site };
		object = '';
	}
	function togglePlatform(side: 'current' | 'target', id: string) {
		scope[side] = toggle(scope[side], id);
		if (scope.depth === 'compact' && !scope.overrides[id]) scope.overrides[id] = 'standard';
	}
	function depth(id: string, value: string) {
		if (value) scope.overrides[id] = value as Depth;
		else delete scope.overrides[id];
	}
	function pick(id: string, value: string) {
		for (const key of ['include', 'exclude'] as const) {
			scope[key] = scope[key].filter(k => k !== id);
			if (value === key) scope[key].push(id);
		}
	}
	function save() {
		if (!valid) return;
		if (panel === 'sites') {
			session.edit({ sites: $state.snapshot(draft.sites), objects: $state.snapshot(draft.objects) });
		} else if (panel === 'scope') {
			session.fields({ scope: $state.snapshot(scope), position: { ...session.data.fields.position, topic: '', question: '' } });
		} else {
			const { name, customer, status, appointment, goals, contacts, summary, constraints } = fields;
			session.fields({ name: name.trim(), customer: customer.trim(), status, appointment: appointment || null, goals, contacts, summary, constraints });
		}
		open = false;
		void session.flush();
	}
</script>

<Dialog bind:open title={titles[panel]} wide>
	{#if panel==='scope'}
		<div class="tbar">
			{#each [['topics',tr.survey.topics],['vendor',tr.survey.vendor],['questions',tr.survey.singleQuestions]] as [id,name] (id)}
				<button class="vt" class:on={tab===id} onclick={()=>tab=id}>{name}</button>
			{/each}
			<div class="spacer"></div>
			<label>{tr.survey.projectDepth} <select class="input" bind:value={scope.depth}>
				{#each Object.entries(depths) as [id,name] (id)}<option value={id}>{name}</option>{/each}
			</select></label>
		</div>
	{/if}
	<div class="survey survey-dialog">
		{#if panel==='project'}
			<div class="survey-form">
				<div class="survey-grid">
					<label>{tr.common.customer}<input class="input" bind:value={fields.customer} maxlength="180"/></label>
					<label>{tr.common.projectName}<input class="input" bind:value={fields.name} maxlength="180"/></label>
				</div>
				<div class="survey-grid">
					<label>{tr.survey.appointment}<input class="input" type="date" bind:value={fields.appointment}/></label>
					<label>{tr.common.status}<select class="input" bind:value={fields.status}>
						{#each Object.entries(states).filter(([key])=>key!=='closed') as [id,name] (id)}<option value={id}>{name}</option>{/each}
					</select></label>
				</div>
				{#each ['contacts','summary','goals','constraints'] as key (key)}
					{@const field=key as 'contacts'|'summary'|'goals'|'constraints'}
					<label>{({contacts:tr.survey.contactsInternal,summary:tr.survey.summaryForTheCustomerReport,goals:tr.survey.goalsInTheCustomerReport,constraints:tr.survey.constraintsInTheCustomerReport})[field]}
						<textarea class="input" maxlength="32000" rows="3" bind:value={fields[field]}></textarea>
					</label>
				{/each}
				<p class="s">{tr.survey.catalogue(template.name, lib.metadata.content_version)}</p>
			</div>
		{:else if panel==='sites'}
			<h3>{tr.survey.sites}</h3>
			<p>{tr.survey.sitesTakeOverTheShared}</p>
			<form class="survey-line" onsubmit={e=>{e.preventDefault();addSite();}}>
				<input class="input" aria-label={tr.survey.newSite} placeholder={tr.survey.siteName} bind:value={location} maxlength="180"/>
				<button class="btn out" disabled={!location.trim()}>{tr.survey.addSite}</button>
			</form>
			{#if site}
				<h3>{tr.survey.objects}</h3>
				<form class="survey-line" onsubmit={e=>{e.preventDefault();addObject();}}>
					<select class="input" aria-label={tr.survey.siteForTheObject} bind:value={site}>
						{#each Object.entries(draft.sites) as [id,name] (id)}<option value={id}>{name}</option>{/each}
					</select>
					<select class="input" aria-label={tr.survey.objectType} bind:value={kind}>
						{#each Object.entries(kinds) as [id,name] (id)}<option value={id}>{name}</option>{/each}
					</select>
					<input class="input" aria-label={tr.survey.newObject} placeholder={tr.survey.objectName} bind:value={object} maxlength="180"/>
					<button class="btn out" disabled={!object.trim()}>{tr.survey.addObject}</button>
				</form>
			{/if}
			{#each Object.keys(draft.sites) as id (id)}
				<div class="survey-place">
					<label>{tr.survey.site2}<input class="input" bind:value={draft.sites[id]} maxlength="180"/></label>
					{#each Object.entries(draft.objects).filter(([,v])=>v.site===id) as [oid,item] (oid)}
						<label>{kinds[item.kind]}<input class="input" bind:value={draft.objects[oid].name} maxlength="180"/></label>
						{#if item.kind==='switch' && !item.parent}
							<label>{tr.survey.rack}<select class="input" bind:value={draft.objects[oid].rack}>
								<option value={null}>{tr.survey.noAssignment}</option>
								{#each Object.entries(draft.objects).filter(([,o])=>o.site===id && o.kind==='rack') as [rid,rack] (rid)}
									<option value={rid}>{rack.name}</option>
								{/each}
							</select></label>
							{#each Object.entries(draft.objects).filter(([,o])=>o.site===id && o.kind==='link') as [fid,link] (fid)}
								<label>{tr.survey.uplink}<span><input type="checkbox" checked={item.fibers.includes(fid)} onchange={()=>item.fibers=toggle(item.fibers,fid)}/> {link.name}</span></label>
							{/each}
						{/if}
					{/each}
				</div>
			{/each}
		{:else if tab==='questions'}
			<p>{tr.survey.singleQuestionsTakePrecedenceOver}</p>
			<input class="input" type="search" aria-label={tr.survey.searchQuestionCatalogue} placeholder={tr.survey.searchQuestionCatalogue} bind:value={search}/>
			{#each matches as q (q.id)}
				<label class="survey-choice"><span>{q.title}<small>{lib.topics.find(t=>t.id===q.topic)?.title} · {depths[q.depth]}{q.activation?tr.survey.conditionalSuffix:''}</small></span>
					<select class="input" value={scope.include.includes(q.id)?'include':scope.exclude.includes(q.id)?'exclude':''} onchange={e=>pick(q.id,e.currentTarget.value)}>
						<option value="">{tr.common.automatic}</option><option value="include">{tr.common.show}</option><option value="exclude">{tr.survey.hide}</option>
					</select>
				</label>
			{:else}<p>{tr.survey.noMatchingQuestions}</p>{/each}
		{:else}
			{#if tab==='vendor'}
				<p>{tr.survey.chooseExistingAndPlannedPlatforms}</p>
			{:else}
				<p>{tr.survey.extendAddsAllRegularQuestions}</p>
			{/if}
			{#each lib.domains.filter(d=>(d.id==='vendor')===(tab==='vendor')) as domain (domain.id)}
				<h3>{domain.title}</h3>
				{#each lib.topics.filter(t=>t.domain===domain.id) as topic (topic.id)}
					{@const id=topic.id}
					<div class="survey-choice">
						{#if topic.vendor}
							<span>{topic.title}</span>
							<label><input type="checkbox" checked={scope.current.includes(id)} onchange={()=>togglePlatform('current',id)}/>{tr.survey.current}</label>
							<label><input type="checkbox" checked={scope.target.includes(id)} onchange={()=>togglePlatform('target',id)}/>{tr.survey.target2}</label>
						{:else}
							<label><input type="checkbox" checked={scope.topics.includes(id)} onchange={()=>scope.topics=toggle(scope.topics,id)}/>{topic.title}</label>
							{#if template.topics.includes(id) && scope.topics.includes(id)}
								<label><input type="checkbox" checked={scope.expanded.includes(id)} onchange={()=>scope.expanded=toggle(scope.expanded,id)}/>{tr.survey.extend}</label>
							{/if}
						{/if}
						<select class="input" aria-label={tr.survey.depth2(topic.title)} value={scope.overrides[id]??''} onchange={e=>depth(id,e.currentTarget.value)}>
							<option value="">{tr.survey.project(depths[scope.depth])}</option>
							{#each Object.entries(depths) as [k,name] (k)}<option value={k}>{name}</option>{/each}
						</select>
					</div>
				{/each}
			{/each}
		{/if}
	</div>
	{#snippet actions()}
		<button class="btn" onclick={()=>open=false}>{tr.common.cancel}</button>
		<button class="btn pri" disabled={!valid || (panel==='sites' && !!(object.trim()||location.trim()))} onclick={save}>{tr.common.apply}</button>
	{/snippet}
</Dialog>
