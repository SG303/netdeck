<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api } from '#lib/api.ts';
	import { dayTime } from '#lib/format.ts';
	import PageHeader from '#lib/components/PageHeader.svelte';
	import Dialog from '#lib/components/Dialog.svelte';
	import Icon from '#lib/components/Icon.svelte';
	import { setTitle } from '#lib/title.svelte.ts';
	import { base, errorText, states, type Summary, type Template, type Saved } from './model';
	import Reuse from './Reuse.svelte';
	import ImportReview from './ImportReview.svelte';
	import type { Reuse as Selection } from './reuse';
	import Editor from './Editor.svelte';
	import type { Catalog } from './editor';
	import Workspace from './Workspace.svelte';
	import './survey.css';

	const id = $derived(page.url.searchParams.get('project') ?? '');
	let list = $state<Summary[]>([]);
	let templates = $state<Template[]>([]);
	let selection = $state<Selection>(), copyLoading = $state(false);
	let catalog = $state.raw<Catalog>();
	let loaded = $state.raw<Saved | null>(null);
	let loading = $state(true), busy = $state(false), error = $state('');
	let name = $state(''), customer = $state(''), appointment = $state(''), template = $state('template.intro');
	let deleting = $state<Summary | null>(null), confirm = $state(false);

	$effect(() => {
		setTitle('Bestandesaufnahme – netdeck');
		const current = id;
		let stale = false;
		loading = true;
		loaded = null;
		error = '';
		void (async () => {
			try {
				if (current === 'library') {
					const info = await api.get<Catalog>(base + '/library');
					if (!stale) catalog = info;
				} else if (current === 'new') {
					selection = undefined; copyLoading = false;
					name = ''; customer = ''; appointment = ''; template = 'template.intro';
					const items = await api.get<Template[]>(base + '/templates');
					if (!stale) templates = items;
				} else if (current) {
					const value = await api.get<Saved>(base + '/projects/' + encodeURIComponent(current) + '?edit=true');
					if (!stale) loaded = value;
				} else {
					const items = await api.get<Summary[]>(base + '/projects');
					if (!stale) list = items;
				}
			} catch (e) { if (!stale) error = errorText(e); }
			finally { if (!stale) loading = false; }
		})();
		return () => { stale = true; };
	});
	async function create(e: SubmitEvent) {
		e.preventDefault();
		if (busy) return;
		busy = true;
		try {
			const created = await api.post<{ id: number }>(base + '/projects', { name: name.trim(), customer: customer.trim(), template, appointment: appointment || null, reuse: selection });
			await goto('/m/survey?project=' + created.id, { replaceState: true });
		} catch (e) { error = errorText(e); }
		finally { busy = false; }
	}
	async function remove() {
		if (!deleting) return;
		try {
			await api.del(base + '/projects/' + deleting.id + '?revision=' + deleting.revision + '&generation=' + deleting.generation);
			list = list.filter(x => x.id !== deleting?.id);
		} catch (e) { error = errorText(e); }
		confirm = false;
	}
</script>

{#if id==='library'&&catalog&&!loading}
 <Editor config={catalog}/>
{:else if loaded?.data.fields.review_import}
 <ImportReview {id} initial={loaded}/>
{:else if loaded}
	{#key id}<Workspace {id} initial={loaded} />{/key}
{:else}
	<PageHeader>
		{#snippet crumbs()}<a href="/m/survey">Bestandesaufnahme</a>{#if id}<Icon name="chevron-right"/><b>{id==='new'?'Neue Aufnahme':'Projekt'}</b>{/if}{/snippet}
		{#snippet actions()}{#if !id}<a class="btn out" href="/m/survey?project=library">Bibliothek</a><a class="btn pri" href="/m/survey?project=new"><Icon name="plus"/>Neue Aufnahme</a>{/if}{/snippet}
	</PageHeader>
	<div class="page survey">
		<div class="wrap">
			{#if error}<p class="down" role="alert">{error}</p>
				{#if id==='new'&&!templates.length}<a class="btn out" href="/m/survey?project=library">Bibliothek prüfen</a>{/if}
			{/if}
			{#if loading}
				<p>Aufnahmen laden …</p>
			{:else if id==='new'}
				{@const selected=templates.find(t=>t.id===template)}
				<h1>Neue Aufnahme</h1>
				<p class="s">Die Vorlage bestimmt den Einstieg. Themen und Tiefe kannst du jederzeit anpassen.</p>
				<form class="survey-form" onsubmit={create}>
					<label>Kunde<input class="input" required maxlength="180" bind:value={customer}/></label>
					<label>Projektname<input class="input" required maxlength="180" bind:value={name}/></label>
					<label>Termin<input class="input" type="date" bind:value={appointment}/></label>
					<label>Projektvorlage<select class="input" bind:value={template}>
						{#each templates as t (t.id)}<option value={t.id}>{t.name}</option>{/each}
					</select></label>
					{#if selected}
						<div class="survey-hint"><strong>{selected.agenda.length} Gesprächsfragen</strong><p>{selected.description}</p></div>
					{/if}
					<Reuse {customer} bind:selection bind:loading={copyLoading}/>
     <div class="survey-line"><button class="btn pri" disabled={busy||copyLoading||!selected||!name.trim()||!customer.trim()}>Aufnahme erstellen</button><a class="btn" href="/m/survey">Abbrechen</a></div>
				</form>
			{:else if !id}
				<h1>Bestandesaufnahme</h1>
				<p class="s">Anforderungen, Infrastruktur und Planungsgrundlagen</p>
				<section class="blk"><h2>Projekte · {list.length}</h2>
				<div class="rows">
					{#each list as item (item.id)}
						<div class="survey-project"><a href="/m/survey?project={item.id}">
							<span><b>{item.name}</b><small>{item.customer}</small></span>
							<span>{states[item.status]}</span><span class="s">{dayTime(item.updated)}</span>
						</a><button class="btn sq" aria-label="{item.name} löschen" onclick={()=>{deleting=item;confirm=true;}}><Icon name="trash"/></button></div>
					{:else}
						<div class="survey-empty">Noch keine Aufnahmen. <a href="/m/survey?project=new">Erste Aufnahme anlegen</a></div>
					{/each}
				</div></section>
			{/if}
		</div>
	</div>
	<Dialog bind:open={confirm} title="Aufnahme löschen?">
		«{deleting?.name}» mit allen Versionen, Standorten, Objekten, Fotos, Pendenzen und Antworten löschen? Vorhandene Sicherungen können diese Daten weiterhin enthalten.
		{#snippet actions()}<button class="btn" onclick={()=>confirm=false}>Abbrechen</button><button class="btn danger" onclick={remove}>Löschen</button>{/snippet}
	</Dialog>
{/if}
