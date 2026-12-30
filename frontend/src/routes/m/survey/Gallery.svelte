<script lang="ts">
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { untrack } from 'svelte';
	import Dialog from '#lib/components/Dialog.svelte';
	import { label, type Photo, type Question } from './model';
	import type { Session } from './session.svelte';

	let { open = $bindable(), session, target, qs, topics }: { open: boolean; session: Session; target: string; qs: Record<string, Question>; topics: Record<string, string> } = $props();
	let selected = $state(untrack(() => target)), all = $state(untrack(() => target === 'project')), zoom = $state(''), deleting = $state('');
	let input: HTMLInputElement;
	const data = $derived(session.data);
	const options = $derived.by(() => {
		const result: Record<string, string> = { project: tr.common.project };
		for (const k in data.sites) result['site:' + k] = data.sites[k];
		for (const k in data.objects) result['object:' + k] = label(data, k);
		for (const k in topics) result['topic:' + k] = tr.survey.topic + topics[k];
		for (const r of [...session.evaluation.rows, ...session.evaluation.shared]) {
			result['question:' + r.context + ':' + r.id] = label(data, r.context) + ' · ' + qs[r.id].title;
		}
		for (const p of Object.values(data.photos)) {
			if (!result[p.target]) {
				const [, ctx, id] = p.target.split(':');
				result[p.target] = label(data, ctx) + ' · ' + qs[id].title;
			}
		}
		return result;
	});
	const photos = $derived(Object.entries(data.photos).filter(([, p]) => all || p.target === selected)
		.sort(([, a], [, b]) => a.target.localeCompare(b.target) || a.position - b.position));
	function change(id: string, patch: Partial<Photo> | null) {
		const next = { ...data.photos };
		if (patch) next[id] = { ...next[id], ...patch };
		else delete next[id];
		session.edit({ photos: next });
	}
	function reorder(i: number, j: number) {
		const next = { ...data.photos };
		const order = photos.slice();
		[order[i], order[j]] = [order[j], order[i]];
		order.filter(([, p]) => p.target === photos[i][1].target).forEach(([id, p], position) => next[id] = { ...p, position });
		session.edit({ photos: next });
	}
	function paste(e: ClipboardEvent) {
		if (open && e.clipboardData?.files.length) { e.preventDefault(); session.upload(selected, [...e.clipboardData.files]); }
	}
</script>

<svelte:window onpaste={paste}/>
<Dialog bind:open wide title={tr.survey.photos}>
	<div class="survey survey-dialog">
		<div class="survey-line">
			<select class="input" aria-label={tr.survey.assignmentOfNewPhotos} bind:value={selected}>
				{#each Object.entries(options) as [key,title] (key)}<option value={key}>{title}</option>{/each}
			</select>
			<label><input type="checkbox" bind:checked={all}/> {tr.survey.showAndAssignAll}</label>
		</div>
		<input hidden type="file" accept="image/jpeg,image/png,image/webp" multiple bind:this={input}
			onchange={()=>{session.upload(selected,[...(input.files??[])]);input.value='';}}/>
		<button class="drop" onclick={()=>input.click()} ondragover={e=>e.preventDefault()} ondrop={e=>{e.preventDefault();if(e.dataTransfer)session.upload(selected,[...e.dataTransfer.files]);}}>
			{session.uploading?tr.common.importing:tr.survey.dropPhotosHereChooseThem}
			<small>{tr.survey.jpegPngOrWebpUp}</small>
		</button>
		{#if session.photoError||session.error}<p role="alert" class="down">{session.photoError||session.error}</p>{/if}
		{#each photos as [id,p],i (id)}
			<div class="entry" class:zoom={zoom===id}>
				<button class="preview" aria-label={tr.survey.changeImageSize} onclick={()=>zoom=zoom===id?'':id}>
					<img loading="lazy" src={session.url+'/photos/'+id+'?generation='+session.generation} alt={p.caption||options[p.target]} style:transform={'rotate('+p.rotation+'deg)'}/>
				</button>
				<div>
					<b>{options[p.target]}</b>
					{#if p.target!==selected}
						<button class="btn out" title={options[selected]} onclick={()=>change(id,{target:selected,approved:false,position:1+Math.max(0,...Object.values(data.photos).map(v=>v.position))})}>{tr.survey.moveToSelection}</button>
					{/if}
					<input class="input" aria-label={tr.survey.caption} placeholder={tr.survey.caption} maxlength="2000" value={p.caption} oninput={e=>change(id,{caption:e.currentTarget.value,approved:false})}/>
					<div class="survey-line">
						<button class="btn out" onclick={()=>change(id,{rotation:(p.rotation+90)%360})}>{tr.survey.rotate}</button>
						<button class="btn out" aria-label={tr.survey.movePhotoUp} disabled={photos[i-1]?.[1].target!==p.target} onclick={()=>reorder(i,i-1)}>↑</button>
						<button class="btn out" aria-label={tr.survey.movePhotoDown} disabled={photos[i+1]?.[1].target!==p.target} onclick={()=>reorder(i,i+1)}>↓</button>
						<label><input type="checkbox" checked={p.approved} onchange={e=>change(id,{approved:e.currentTarget.checked})}/> {tr.survey.releaseImageAndCaptionFor}</label>
						{#if deleting===id}
							<button class="btn out" onclick={()=>change(id,null)}>{tr.survey.confirmDeletion}</button>
							<button class="btn" onclick={()=>deleting=''}>{tr.common.cancel}</button>
						{:else}<button class="btn" onclick={()=>deleting=id}>{tr.common.remove}</button>{/if}
					</div>
				</div>
			</div>
		{:else}<p>{tr.survey.noPhotosHereYetNew}</p>{/each}
	</div>
	{#snippet actions()}<button class="btn pri" onclick={()=>open=false}>{tr.common.close2}</button>{/snippet}
</Dialog>

<style>
	.drop { width:100%; border:1px dashed var(--line-strong); border-radius:8px; text-align:center; padding:16px; color:var(--accent) }
	.drop:hover { background:var(--hover) }
	.entry { display:grid; grid-template-columns:150px minmax(0,1fr); gap:18px; padding:14px 0; border-bottom:1px solid var(--line) }
	.entry.zoom { grid-template-columns: minmax(0,1fr) }
	.preview { width:150px; height:150px; background:var(--surface); cursor:zoom-in }
	.zoom .preview { margin:auto; height:min(82vw,760px); width:min(82vw,760px); cursor:zoom-out }
	img { width:100%; height:100%; object-fit:contain }
</style>
