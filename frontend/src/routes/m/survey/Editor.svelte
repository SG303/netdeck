<script lang="ts">
	import { untrack } from 'svelte';
	import { SvelteMap } from "svelte/reactivity";
	import { beforeNavigate, goto } from '$app/navigation';
	import { askDiscard } from '#lib/ask.svelte.ts';
	import PageHeader from '#lib/components/PageHeader.svelte';
	import Dialog from '#lib/components/Dialog.svelte';
	import { api } from '#lib/api.ts';
	import { base, errorText, newId, type Library } from './model';
	import { blank, classifications, keys, merged, sections, title, type Catalog, type Section, type Personal, type Definition } from './editor';
	import QuestionForm from './QuestionForm.svelte';
	import RuleForm from './RuleForm.svelte';
	import TemplateForm from './TemplateForm.svelte';
	import Preview from './Preview.svelte';

	let { config }: { config: Catalog } = $props();
	const standard = untrack(() => config.standard);
	let revision = $state(untrack(() => config.revision));
	let lib = $state(untrack(() => merged(standard, config.personal)));
	let section = $state<Section>('templates'), id = $state('template.intro'), query = $state(''), filter = $state(''), error = $state(untrack(() => config.issue ?? '')), message = $state('');
	let busy = $state(false), preview = $state(false), updates = $state(false), importing = $state(false), resetting = $state(false), upload: HTMLInputElement;
	let changes = $state.raw(untrack(() => config.updates));
	async function markSeen() {
		try { await api.put(base + '/library/seen?generation=' + config.generation); changes = {}; }
		catch (e) { error = errorText(e); updates = false; }
	}
	let incoming = $state.raw<Personal>();
	const originals = new SvelteMap<string, Definition>();
	for (const k of keys) for (const x of standard[k]) originals.set(x.id, x);
	// Imports replace the library. During editing only the selected definition changes.
	const custom = new SvelteMap<string, string>();
	const defaults = new Map([...originals].map(([key, item]) => [key, JSON.stringify(item)]));
	function track(item: Definition) {
		const json = JSON.stringify(item);
		if (defaults.get(item.id) === json) custom.delete(item.id);
		else custom.set(item.id, json);
	}
	function trackAll(personal: Personal) {
		custom.clear();
		for (const k of keys) for (const item of personal[k] ?? []) track(item);
	}
	untrack(() => trackAll(config.personal));
	let baseline = $state.raw(new Map(custom));
	function personal(library: Library) {
		const data: Personal = { format_version: '1.2' };
		for (const k of keys) Object.assign(data, { [k]: library[k].filter(entry => custom.has(entry.id)) });
		return data;
	}
	let known = $state.raw(untrack(() => new Set(keys.flatMap(k => lib[k].map(x => x.id)))));
	const dirty = $derived(custom.size !== baseline.size || [...custom].some(([key, json]) => baseline.get(key) !== json));
	const draft = $derived({ revision, generation: config.generation, personal: personal(lib) });
	const index = $derived(lib[section].findIndex(x => x.id === id));
	const selected = $derived(lib[section][index]);
	$effect(() => { if (selected) track(selected); });
	const matches = $derived(lib[section].filter(x => (!filter || (filter === 'mine' ? custom.has(x.id) : !custom.has(x.id))) && (title(x) + ' ' + x.id).toLowerCase().includes(query.trim().toLowerCase())));
	const related = $derived(lib.rules.filter(r => r.conditions.some(c => c.question === id) || r.actions.some(a => a.target === id)));
	function go(k: Section, key?: string) {
		section = k; id = key ?? lib[k][0]?.id ?? ''; query = filter = ''; message = '';
	}
	function add(copy = false) {
		const next: Definition = copy ? structuredClone($state.snapshot(selected)) : blank(section, lib);
		if (copy) {
			if ('vendor' in next && next.vendor) { delete next.vendor; next.domain = 'general'; }
			next.id = 'personal.' + section + '.' + newId();
			if ('version' in next) next.version = 1;
			if ('name' in next) next.name += ' · Kopie';
			else if ('answer' in next) next.title = next.title.slice(0, -1) + ' (Kopie)?';
			else next.title += ' · Kopie';
		}
		const items: Definition[] = lib[section];
		items.unshift(next); go(section, next.id);
	}
	function reset() {
		const original = originals.get(id);
		const items: Definition[] = lib[section];
		custom.delete(id);
		if (original) items.splice(index, 1, structuredClone(original));
		else { items.splice(index, 1); go(section); }
		resetting = false;
	}
	async function save() {
		busy = true; error = message = '';
		try {
			const snapshot = new Map(custom);
			const result = await api.put<{ revision: number }>(base + '/library', draft);
			revision = result.revision; baseline = snapshot;
			known = new Set(keys.flatMap(k => lib[k].map(x => x.id)));
			message = 'Gespeichert · Änderungen gelten für neue Aufnahmen.';
		} catch (e) { error = errorText(e); }
		finally { busy = false; }
	}
	async function read() {
		const file = upload.files?.[0]; upload.value = '';
		if (!file) return;
		busy = true; error = message = '';
		try {
			if (file.size > 5 * 1024 * 1024) throw Error('Die Datei ist grösser als 5 MiB.');
			const value = JSON.parse(await file.text()) as Personal;
			await api.post(base + '/library/preview', { ...draft, personal: value });
			incoming = value; importing = true;
		} catch (e) { error = e instanceof SyntaxError ? 'Keine gültige JSON-Datei.' : errorText(e); }
		finally { busy = false; }
	}
	function apply() {
		if (!incoming) return;
		lib = merged(standard, incoming); trackAll(incoming);
		const first = keys.find(k => incoming?.[k]?.length) ?? 'templates'; go(first, incoming[first]?.[0]?.id); importing = false; message = 'Import geprüft. Zum Übernehmen die Bibliothek speichern.';
	}
	let leaving = false;
	beforeNavigate((nav) => {
		if (!dirty || leaving) return;
		nav.cancel(); // when the tab closes, this makes the browser ask
		if (nav.type === 'leave' || !nav.to) return;
		const target = nav.to.url, steps = nav.type === 'popstate' ? nav.delta : undefined;
		void askDiscard().then(yes => {
			if (!yes) return;
			leaving = true;
			if (steps) history.go(steps); else void goto(target);
		});
	});
</script>

<PageHeader>
 {#snippet crumbs()}<a href="/m/survey">Bestandesaufnahme</a> / <b>Bibliothek</b>{/snippet}
 {#snippet actions()}
 <button class="btn" onclick={()=>updates=true}>Neuerungen{Object.keys(changes).length?' · '+Object.keys(changes).length:''}</button>
 <input type="file" hidden accept="application/json,.json" bind:this={upload} onchange={()=>void read()}/>
 <button class="btn out" disabled={busy} onclick={()=>upload.click()}>Importieren</button>
 {#if !dirty}<a class="btn out" href={base+'/library/export'} download="netdeck-bibliothek.json">JSON exportieren</a>{/if}
 <button class="btn out" onclick={()=>preview=true}>Vorschau</button>
 <button class="btn pri" disabled={busy||!dirty} onclick={()=>void save()}>Speichern</button>
 {/snippet}
</PageHeader>
<div class="tbar survey-bar">
 {#each keys as k (k)}<button class="vt" class:on={section===k} onclick={()=>go(k)}>{sections[k]}</button>{/each}
 <div class="spacer"></div><span class="hint">{dirty?'Ungespeichert · ':''}{custom.size} persönlich</span>
</div>
{#if error}<div class="survey-alert" role="alert">{error}</div>{:else if message}<div class="survey-alert" role="status">{message}</div>{/if}
<div class="survey survey-work editor">
 <aside>
 <div class="filters">
 <input type="search" class="input" bind:value={query} placeholder="Bibliothek durchsuchen" aria-label="Bibliothek durchsuchen"/>
 <div class="survey-line">
 <select class="input" bind:value={filter} aria-label="Herkunft filtern">
 <option value="">Alle · {matches.length}</option><option value="mine">Persönlich</option><option value="base">Standard</option>
 </select>
 <button class="btn pri" onclick={()=>add()}>+ Neu</button>
 </div>
 </div>
 <div class="choices">
 {#each matches as item (item.id)}
 <button class="survey-topic" class:current={item.id===id} onclick={()=>{id=item.id;message='';}}>
 {title(item)||'Neuer Eintrag'}{#if custom.has(item.id)}<span>Eigen</span>{/if}
 </button>
 {:else}<p>Keine passenden Einträge.</p>{/each}
 </div>
 </aside>
 {#if selected}
 {#key id}
 <div class="survey-list">
 <div class="edit">
 <div class="survey-line">
 <small>{originals.has(id)?custom.has(id)?'Angepasster Standard':'Netdeck-Standard':'Eigener Eintrag'}</small>
 <div class="spacer"></div>
 <button class="btn out" onclick={()=>add(true)}>Duplizieren</button>
 {#if custom.has(id)}<button class="btn out" onclick={()=>resetting=true}>{originals.has(id)?'Zurücksetzen':'Entfernen'}</button>{/if}
 </div>
 {#if section==='questions'}
 <QuestionForm bind:q={lib.questions[index]} {lib} locked={known.has(id)}/>
 {:else if section==='rules'}
 <RuleForm bind:r={lib.rules[index]} {lib} {config}/>
 {:else if section==='templates'}
 <TemplateForm bind:t={lib.templates[index]} {lib}/>
 {:else if section==='knowledge'}
 {@const h=lib.knowledge[index]}
 <label>Titel<input class="input" bind:value={h.title}/></label>
 <label>Einordnung<select class="input" bind:value={h.classification}>{#each Object.entries(classifications) as [k,n] (k)}<option value={k}>{n}</option>{/each}</select></label>
 <label>Interner Hinweis<textarea class="input" rows="6" bind:value={h.text}></textarea></label>
 {:else}
 {@const t=lib.topics[index]}
 <label>Themenname<input class="input" bind:value={t.title}/></label>
 <label>Bereich<select class="input" disabled={known.has(id)} bind:value={t.domain}>
 {#each lib.domains.filter(d=>d.id!=='vendor'||t.vendor) as d (d.id)}<option value={d.id}>{d.title}</option>{/each}
 </select></label>
 <h3>Fragen zum Thema</h3>
 {#each lib.questions.filter(q=>q.topic===id) as q (q.id)}
 <button class="survey-ref" onclick={()=>go('questions',q.id)}>{q.title}</button>
 {:else}<small>Wähle dieses Thema beim Erstellen einer Frage.</small>{/each}
 {/if}
 {#if related.length}
 <h3>Verknüpfte Regeln</h3>
 {#each related as r (r.id)}<button class="survey-ref" onclick={()=>go('rules',r.id)}>{r.name}</button>{/each}
 {/if}
 {#if section==='questions'||section==='topics'}
 <h3>Verwendet in</h3>
 {#each lib.templates.filter(t=>t.topics.includes(id)||t.agenda.includes(id)||t.checklist?.includes(id)) as t (t.id)}
 <button class="survey-ref" onclick={()=>go('templates',t.id)}>{t.name}</button>
 {:else}<small>In keiner Vorlage ausdrücklich ausgewählt.</small>{/each}
 {/if}
 {#if section==='knowledge'}
 <h3>Verknüpfte Fragen</h3>
 {#each lib.questions.filter(q=>q.knowledge.includes(id)) as q (q.id)}
 <button class="survey-ref" onclick={()=>go('questions',q.id)}>{q.title}</button>
 {/each}
 {/if}
 <small>{id}</small>
 </div>
 </div>
 {/key}
 {/if}
</div>
{#if preview}<Preview bind:open={preview} {lib} {section} {id} {draft}/>{/if}
<Dialog bind:open={updates} title="Neuerungen im Standardkatalog" wide>
 <div class="survey survey-dialog">
 <p>Persönliche Anpassungen bleiben erhalten. Mit «Zurücksetzen» übernimmst du den aktuellen Standard. Angepasste, entfernte Einträge bleiben unter «Persönlich» verfügbar. Bestehende Aufnahmen behalten ihren Stand.</p>
 {#each keys as k (k)}
 {@const changed=standard[k].filter(x=>changes[x.id])}
 {#if changed.length}
 <h3>{sections[k]} · {changed.length}</h3>
 {#each changed as item (item.id)}
 <button class="survey-topic" onclick={()=>{go(k,item.id);updates=false;}}>
 {title(item)}<span>{changes[item.id]==='new'?'Neu':'Geändert'}{custom.has(item.id)?' · Persönliche Fassung aktiv':''}</span>
 </button>
 {/each}
 {/if}
 {/each}
 {#each Object.keys(changes).filter(key=>changes[key]==='removed') as key (key)}
 <p>Aus dem Standard entfernt · {key}</p>
 {/each}
 {#each lib.changelog as release (release.version)}<h3>{release.version} · {release.date}</h3><p>{release.summary}</p>{/each}
 </div>
 {#snippet actions()}
 {#if Object.keys(changes).length}<button class="btn out" onclick={()=>void markSeen()}>Als gelesen markieren</button>{/if}
 <button class="btn out" onclick={()=>updates=false}>Schliessen</button>{/snippet}
</Dialog>
<Dialog bind:open={resetting} title={originals.has(id)?'Aktuellen Standard übernehmen?':'Eintrag entfernen?'}>
 {selected?title(selected):''}
 <p>Die Änderung gilt erst nach dem Speichern. Bestehende Aufnahmen bleiben unverändert.</p>
 {#snippet actions()}<button class="btn" onclick={()=>resetting=false}>Abbrechen</button><button class="btn pri" onclick={reset}>Bestätigen</button>{/snippet}
</Dialog>
<Dialog bind:open={importing} title="Geprüfte Bibliothek laden?">
 {#if incoming}{#each keys as k (k)}<p>{sections[k]} · {incoming[k]?.length??0}</p>{/each}{/if}
 <p>Ersetzt den aktuellen Entwurf mit allen persönlichen Anpassungen. Erst «Speichern» ersetzt deine gespeicherte Bibliothek.</p>
 {#snippet actions()}<button class="btn" onclick={()=>importing=false}>Abbrechen</button><button class="btn pri" onclick={apply}>Entwurf laden</button>{/snippet}
</Dialog>

<style>
 aside{width:clamp(255px,27vw,390px);display:flex;flex-direction:column;min-height:0;border-right:1px solid var(--line)}
 .filters{padding:12px 16px 4px}.filters .survey-line{margin:10px 0}
 .choices{overflow:auto;padding:0 10px 24px}
 .choices .survey-topic{padding:11px;line-height:1.4;overflow-wrap:anywhere}
 .edit{max-width:800px;margin:0 auto;padding:20px 32px 64px;overflow-wrap:anywhere}
 .edit :global(h3){font-size:14px;margin:20px 0 7px}
 .edit :global(summary){cursor:pointer;color:var(--accent);padding:10px 0}
 .edit :global(label){color:var(--soft);display:block;margin:7px 0}
 .edit :global(.survey-line){margin:10px 0}
 .edit :global(.survey-line .input){min-width:0}
 .edit :global(.survey-choice label){margin:0}
 .edit :global(.survey-ref){display:block}
</style>
