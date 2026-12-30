<script lang="ts">
	import { onMount, untrack } from 'svelte';
	import { api } from '#lib/api.ts';
	import PageHeader from '#lib/components/PageHeader.svelte';
	import Dialog from '#lib/components/Dialog.svelte';
	import { dayTime } from '#lib/format.ts';
	import { errorText } from './model';
	import type { Session } from './session.svelte';
	import type { Report, Issue } from './report';
	import ReportView from './ReportView.svelte';

	let { session, resume }: { session: Session; resume: (issue?: Issue) => Promise<void> } = $props();
	const fields = $derived(session.data.fields);
	const closed = $derived(fields.status === 'closed');
	let tab = $state(untrack(() => closed ? 'Berichte' : 'Prüfung'));
	let report = $state.raw<Report>(), version = $state(0), busy = $state(false), error = $state('');
	let confirm = $state(false), acknowledge = $state(false);
	const review = $derived(report?.review);
	const gaps = $derived(Object.values(review?.groups ?? {}).reduce((n, group) => n + group.length, 0));
	const current = $derived(version === 0);
	const caption = $derived(version ? 'Version ' + version : closed ? 'Version ' + (report?.versions[0]?.number ?? '…') : 'Arbeitsstand');
	async function load(number: number, next: string) {
		busy = true; error = '';
		try {
			if (!await session.flush()) throw Error(session.error);
			report = await api.post<Report>(session.url + '/report', { ...session.checkpoint(), version: number });
			version = number; tab = next;
		} catch (e) { error = errorText(e); }
		finally { busy = false; }
	}
	onMount(() => { void load(0, tab); });
	async function finish() {
		busy = true;
		try {
			if (!await session.flush()) throw Error(session.error);
			await api.post(session.url + (closed ? '/reopen' : '/complete'), { ...session.checkpoint(), ...(!closed ? { acknowledge } : {}) });
			window.location.reload();
		} catch (e) { error = errorText(e); confirm = false; busy = false; }
	}
</script>

<PageHeader>
 {#snippet crumbs()}<a href="/m/survey">Bestandesaufnahme</a> / <b>{fields.customer} · {fields.name}</b>{/snippet}
 {#snippet actions()}
 {#if !closed}<button class="btn out" onclick={()=>void resume()}>Zur Erfassung</button>{/if}
 {#if !current}
 <button class="btn pri" disabled={busy} onclick={()=>void load(0,tab)}>{closed?'Neueste Version':'Zum Arbeitsstand'}</button>
 {:else if report}
 <button class="btn pri" disabled={busy} onclick={()=>{if(!closed&&tab!=='Prüfung'){tab='Prüfung';return;}acknowledge=false;confirm=true;}}>{closed?'Wieder öffnen':tab==='Prüfung'?'Abschliessen':'Abschluss prüfen'}</button>
 {/if}
 {/snippet}
</PageHeader>
<div class="tbar survey-bar">
 {#each ['Prüfung','Berichte','Versionen'] as name (name)}
 <button class="vt" class:on={tab===name} disabled={busy} onclick={()=>tab=name}>{name}{name==='Versionen'&&report?' · '+report.versions.length:''}</button>
 {/each}
 <div class="spacer"></div><b>{caption}</b><span class="s">{closed||version?' · abgeschlossen':''}</span>
</div>
{#if error}<div class="survey-alert" role="alert">{error} <button class="btn out" onclick={()=>window.location.reload()}>Neu laden</button></div>{/if}
{#if busy}<p class="survey-empty">Aufnahme wird geprüft …</p>
{:else if report && review}
 {#if tab==='Prüfung'}
 <div class="page survey"><div class="review">
 <main>
 <h1>Abschlussprüfung</h1>
 <p>{review.answered} von {review.total} Fragen beantwortet · {review.done} bearbeitet · <b>{review.required} Pflicht offen</b></p>
 <progress max={review.total||1} value={review.done}></progress>
 <h2>Offene Punkte · {gaps}</h2>
 {#each Object.entries(review.groups) as [name,items] (name)}
 <details>
 <summary>{name}<span>{items.length}</span></summary>
 {#each items as item,i (i)}
 <div class="fact"><div><small>{item.where}</small>{item.text}</div>
 {#if !closed&&current}<button class="btn out" onclick={()=>void resume(item)}>Ansehen</button>{/if}</div>
 {/each}
 </details>
 {:else}<p>Keine offenen Punkte für den Abschluss.</p>{/each}
 {#if review.risks.length}
 <h2>Bewusst akzeptierte Risiken</h2>
 {#each review.risks as risk,i (i)}<p><b>{risk.where}</b> · {risk.text}<small>{risk.reason}</small></p>{/each}
 {/if}
 <h2>Freigaben für Kunden</h2>
 <p>Nur freigegebene Angaben und Bilder erscheinen in Kundenausgaben. Interne Notizen und Befunde bleiben intern.</p>
 {#if review.approvals.length}
 <details><summary>Ohne Freigabe ausgeblendet<span>{review.approvals.length}</span></summary>
 {#each review.approvals as item,i (i)}<div class="fact"><div><small>{item.where}</small>{item.text}</div>
 {#if !closed&&current}<button class="btn out" onclick={()=>void resume(item)}>Prüfen</button>{/if}</div>{/each}
 </details>
 {/if}
 </main>
 <aside><h2>Planungsreife</h2>
 <p class="s">Fehlende kritische Angaben und Konflikte können die Planung verhindern, auch wenn das Gespräch abgeschlossen ist.</p>
 {#each review.domains as d (d.title)}
 {#if d.causes.length}
 <details>
 <summary class="fact">{d.title}<span class:down={d.level==='Unzureichend'}>{d.level}</span></summary>
 {#each d.causes as cause,i (i)}
 <div class="cause">
 <small>{cause.where}</small>
 {#if !closed&&current}<button class="survey-ref" onclick={()=>void resume(cause)}>{cause.text}</button>
 {:else}{cause.text}{/if}
 </div>
 {/each}
 </details>
 {:else}
 <div class="fact"><span>{d.title}</span><b class:s={d.level==='Nicht beurteilt'}>{d.level}</b></div>
 {/if}
 {/each}
 </aside>
 </div></div>
 {:else if tab==='Versionen'}
 <div class="page survey"><div class="wrap">
 <h1>Abgeschlossene Versionen</h1>
 <p class="s">Frühere Berichte, Berechnungen und Fotofreigaben bleiben erhalten. Beim erneuten Abschluss entsteht eine neue Version.</p>
 {#each report.versions as v (v.number)}
 <div class="fact"><div><b>Version {v.number}</b><small>{dayTime(v.completed)}</small></div>
 <button class="btn out" onclick={()=>void load(closed&&v.number===report?.versions[0].number?0:v.number,'Prüfung')}>Prüfung ansehen</button>
 <button class="btn out" onclick={()=>void load(closed&&v.number===report?.versions[0].number?0:v.number,'Berichte')}>Bericht ansehen</button></div>
 {:else}<p class="survey-empty">Noch keine abgeschlossene Version.</p>{/each}
 </div></div>
 {:else}
 <ReportView {report} {session} version={version||(closed?report.versions[0].number:0)}/>
 {/if}
{/if}
<Dialog bind:open={confirm} title={closed?'Aufnahme wieder öffnen?':'Aufnahme abschliessen?'}>
 {#if closed}
 Der letzte Stand wird wieder bearbeitbar. Alle abgeschlossenen Versionen bleiben unverändert.
 {:else}
 <p>Die aktuelle Aufnahme mit Berechnungen, Bericht und Fotos als Version {(report?.versions.length??0)+1} sichern.</p>
 {#if gaps}<label><input type="checkbox" bind:checked={acknowledge}/> Ich habe die offenen Punkte ({gaps}) geprüft und möchte trotzdem abschliessen.</label>{/if}
 {/if}
 {#snippet actions()}
 <button class="btn" disabled={busy} onclick={()=>confirm=false}>Abbrechen</button>
 <button class="btn pri" disabled={busy||(!closed&&!!gaps&&!acknowledge)} onclick={()=>void finish()}>{closed?'Bearbeitung starten':'Version speichern'}</button>
 {/snippet}
</Dialog>
<style>
 .review{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(310px,1fr);gap:42px;max-width:1160px;margin:0 auto;padding:26px 30px}
 aside{border-left:1px solid var(--line);padding-left:24px}
 progress{height:9px;width:100%;display:block}
 main h2{margin:26px 0 10px}
 .fact,summary{display:flex;align-items:center;justify-content:space-between;gap:12px;border-top:1px solid var(--line);padding:11px 0;overflow-wrap:anywhere}
 .fact>div:first-child{flex:1;white-space:pre-line}
 .fact b,aside summary{font-weight:500}
 .cause{margin:0 8px 12px 18px;overflow-wrap:anywhere}
 aside summary.fact{gap:7px;justify-content:start}
 aside summary span{font-weight:600}
 summary{cursor:pointer;justify-content:start;font-weight:550}
 summary span{margin-left:auto;font-variant-numeric:tabular-nums}
 summary:before{content:'›';font-size:18px;color:var(--soft)}
 details[open] summary:before{transform:rotate(90deg)}
 summary:hover{background:var(--hover)}
 @media(max-width:1100px){.review{grid-template-columns:1fr}aside{border:0;padding:0}}
</style>
