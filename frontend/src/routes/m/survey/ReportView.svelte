<script lang="ts">
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { tick, untrack } from 'svelte';
	import { download } from '#lib/api.ts';
	import { toast } from '#lib/toast.svelte.ts';
	import { errorText, toggle } from './model';
	import type { Session } from './session.svelte';
	import { clipboard, copyReport, type Report, type Tables } from './report';

	let { report, session, version }: { report: Report; session: Session; version: number } = $props();
	const available = $derived(Object.keys(report.public).filter(k => report.public[k].length > 1));
	let selected = $state(untrack(() => [...available]));
	let requests = $state(false), appendix = $state(true), branding = $state(true), formatted = $state(true);
	let busy = $state(false), error = $state(''), paper = $state<HTMLElement>();
	const brand = $derived(report.brand);
	const title = $derived(requests ? 'Offene Kundenanfragen' : 'Bestandesaufnahme');
	const tables = $derived<Tables>(requests ? { 'Übersicht': report.public['Übersicht'].slice(0, 4), 'Kundenanfragen': report.public['Pendenzen'] } : Object.fromEntries(available.filter(n => selected.includes(n)).map(n => [n, report.public[n]])));
	const hasTables = $derived(Object.keys(tables).length > 0);
	async function copy(name?: string) {
		error = '';
		try {
			await copyReport(clipboard(name ? { [name]: tables[name] } : tables, name ? '' : title), formatted);
			toast((name || title) + tr.survey.copied);
		} catch (e) { error = errorText(e); }
	}
	async function print() {
		error = ''; busy = true;
		try {
			await tick();
			await Promise.all(Array.from(paper!.querySelectorAll('img'), image => image.decode()));
			await document.fonts.ready;
			window.print();
		} catch { error = tr.survey.anImageCouldNotBe; }
		finally { busy = false; }
	}
	async function excel(kind: 'internal' | 'customer' | 'requests') {
		error = ''; busy = true;
		try {
			if (!await session.flush()) throw Error(session.error);
			await download(session.url + '/excel/' + kind, 'Bestandesaufnahme.xlsx', { ...session.checkpoint(), version });
		} catch (e) { error = errorText(e); }
		finally { busy = false; }
	}
</script>

<div class="survey report-layout">
 <aside>
 <h2>{tr.survey.output}</h2>
 <label><input type="radio" bind:group={requests} value={false}/> {tr.survey.customerReport}</label>
 <label><input type="radio" bind:group={requests} value={true}/> {tr.survey.customerRequests} {report.public['Pendenzen'].length-1}</label>
 {#if !requests}
 <h2>{tr.survey.chapters}</h2>
 {#each available as name (name)}
 <label><input type="checkbox" checked={selected.includes(name)} onchange={()=>selected=toggle(selected,name)}/>{name}</label>
 {/each}
 {#if report.photos.length}<label><input type="checkbox" bind:checked={appendix}/> {tr.survey.photoAppendix(report.photos.length)}</label>{/if}
 {/if}
 {#if Object.values(brand).some(Boolean)}<label><input type="checkbox" bind:checked={branding}/> {tr.survey.useReportBranding}</label>{/if}
 <button class="btn pri" disabled={busy||!hasTables} onclick={()=>void print()}>{tr.common.printPdf}</button>
 <h2>{tr.survey.clipboard}</h2>
 <select class="input" aria-label={tr.survey.copyFormat} bind:value={formatted}><option value={true}>{tr.survey.formatted}</option><option value={false}>{tr.survey.textOnly}</option></select>
 <button class="btn out" disabled={!hasTables} onclick={()=>void copy()}>{tr.survey.copySelection}</button>
 <small>{tr.survey.headingsAndTablesWithoutImages}</small>
 <h2>{tr.survey.excel}</h2>
 {#if requests}
 <button class="btn out" disabled={busy} onclick={()=>void excel('requests')}>{tr.survey.customerRequestsAsExcel}</button>
 {:else}
 <small>{tr.survey.allTablesRegardlessOfThe}</small>
 <button class="btn out" disabled={busy} onclick={()=>void excel('customer')}>{tr.survey.excelForCustomers}</button>
 <details><summary>{tr.survey.internalOutput}</summary><small>{tr.survey.alsoContainsPrivateNotesFindings}</small>
 <button class="btn out" disabled={busy} onclick={()=>void excel('internal')}>{tr.survey.internalExcel}</button></details>
 {/if}
 {#if error}<p class="down" role="alert">{error}</p>{/if}
 </aside>
 <div class="preview">
 <article class="survey-paper" bind:this={paper}>
 <header>
 {#if branding&&brand.logo}<img src={brand.logo} alt="Firmenlogo"/>{/if}
 {#if branding&&brand.company}<div>{brand.company}</div>{/if}
 <h1>{title}</h1>
 {#if branding&&brand.technician}<div>{brand.technician}</div>{/if}
 </header>
 {#each Object.entries(tables) as [name,rows] (name)}
 <section>
 <div class="survey-line"><h2>{name}</h2><div class="spacer"></div><button class="btn" aria-label={tr.survey.copy(name)} onclick={()=>void copy(name)}>{tr.common.copy}</button></div>
 {#if rows.length===1}
 <p>Keine offenen Kundenanfragen.</p>
 {:else}
 <table class:requirements={name==='Anforderungen'} class:answers={name==='Fragen und Antworten'} class:intro={name==='Übersicht'}>
 <thead><tr>{#each rows[0] as heading,i (i)}<th>{heading}</th>{/each}</tr></thead>
 <tbody>{#each rows.slice(1) as row,i (i)}
 <tr>{#each row as cell,j (j)}<td>{cell}</td>{/each}</tr>
 {/each}</tbody>
 </table>
 {/if}
 </section>
 {:else}<p>{tr.survey.chooseAtLeastOneChapter}</p>{/each}
 {#if !requests&&appendix&&report.photos.length}
 <section class="images">
 <h2>Fotoanhang</h2>
 {#each report.photos as photo (photo.id)}
 <figure>
 <div class="frame"><img class:vertical={photo.rotation%180!==0} src={session.url+'/photos/'+photo.id+'?version='+version+'&generation='+session.generation} alt={photo.caption||'Standortfoto'} style:transform={'rotate('+photo.rotation+'deg)'}/></div>
 <figcaption>{photo.caption}</figcaption>
 </figure>
 {/each}
 </section>
 {/if}
 {#if branding&&brand.footer}<footer>{brand.footer}</footer>{/if}
 </article>
 </div>
</div>
<style>
 .report-layout{display:flex;min-height:0;flex:1}
 aside{width:252px;flex:none;border-right:1px solid var(--line);overflow:auto;padding:19px 17px}
 aside h2{margin:22px 0 7px}
 aside h2:first-child{margin-top:0}
 label{display:flex;gap:8px;align-items:center;padding:5px 0;cursor:pointer}
 aside .btn{width:100%;justify-content:center;margin:9px 0 4px}
 summary{cursor:pointer;color:var(--soft);padding:10px 0}
 .preview{flex:1;min-width:0;background:var(--surface);overflow:auto;padding:24px}
 .survey-paper{max-width:1040px;margin:0 auto;background:var(--surface-2);border:1px solid var(--line);border-radius:6px;padding:32px;overflow-wrap:anywhere}
 header{padding-bottom:18px;border-bottom:2px solid var(--accent)}
 header img{float:right;max-height:54px;max-width:160px}
 .survey-paper h1{font-size:18px;margin:4px 0}
 .survey-paper h2{font-size:15px;margin:0;text-transform:none;letter-spacing:normal;font-weight:600;color:inherit}
 section{margin-top:22px}
 .survey-line{margin-bottom:8px}
 table{width:100%;table-layout:fixed;border-collapse:collapse}
 .survey-paper table :is(td,th){font-size:12px;font-weight:400;height:auto;line-height:1.5;padding:8px;border-bottom:1px solid var(--line);white-space:pre-wrap;overflow-wrap:anywhere;vertical-align:top;text-align:left}
 .intro th:first-child{width:24%}
 .requirements th:nth-child(3),.answers th:nth-child(3){width:10%}
 .requirements th:nth-child(4){width:11%}
 .requirements th:nth-child(5),.answers th:nth-child(4){width:28%}
 .requirements th:nth-child(6),.answers th:nth-child(5){width:22%}
 .survey-paper table th{font-weight:600;background:var(--hover)}
 footer{margin-top:25px;border-top:1px solid var(--line);padding-top:12px;white-space:pre-line}
 figure{margin:18px 0;text-align:center;break-inside:avoid}
 .frame{height:300px;display:grid;place-items:center}
 .frame img{width:100%;height:300px;object-fit:contain}
 .frame img.vertical{width:300px}
 figcaption{margin-top:6px;white-space:pre-line}
 @media print {
  @page{size:A4 landscape;margin:14mm}
  :global(html:has(.survey-paper)),:global(body:has(.survey-paper)),:global(.canvas:has(.survey-paper)),:global(.inset:has(.survey-paper)),.report-layout,.preview,.survey-paper{display:block!important;overflow:visible!important;max-width:none;height:auto;margin:0;padding:0;border:0;background:white!important;color:#182b44!important;color-scheme:light}
  :global(body:has(.survey-paper) *:not(:has(.survey-paper),.survey-paper,.survey-paper *)),.survey-paper button{display:none!important}
  .survey-paper{font:10pt/1.4 Arial,sans-serif}
  .survey-paper h1{font-size:23px;line-height:inherit;letter-spacing:-.01em}
  .survey-paper h2{line-height:inherit}
  header{border-bottom-color:#4166e0}
  .survey-paper table :is(th,td){color:#182b44;border-bottom:1px solid #cad3df;font-size:9pt;padding:1.6mm}
  .survey-paper table th{background:#edf2f7;print-color-adjust:exact}
  .survey-line,h2{break-after:avoid}
  .images{break-before:page}
  tr{break-inside:avoid}
  .frame,.frame img{height:125mm}
  .frame img.vertical{width:125mm}
 }
</style>
