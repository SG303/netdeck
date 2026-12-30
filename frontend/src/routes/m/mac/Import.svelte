<script lang="ts">
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { serverText } from '#lib/i18n/messages.ts';
	import { untrack } from 'svelte';
	import { api } from '#lib/api.ts';
	import { base, formats, errorText, type Capture, type Preview } from './model';

	let { label, result = $bindable(null), previous, peers = [], initial }: {
		label: string; result: Capture | null; previous?: Capture; peers?: Capture[];
		/** A saved capture to start from when correcting it. */
		initial?: Capture;
	} = $props();
	const seed = untrack(() => initial);

	let raw = $state(seed?.raw ?? '');
	// Keep very large pastes out of the browser's editable text layout.
	function paste(event: ClipboardEvent & { currentTarget: HTMLTextAreaElement }) {
		const text = event.clipboardData?.getData('text/plain');
		if (!text || text.length <= 100_000) return;
		event.preventDefault();
		const field = event.currentTarget;
		raw = raw.slice(0,field.selectionStart) + text + raw.slice(field.selectionEnd);
	}
	let format = $state(seed?.format ?? 'auto');
	let columns = $state(seed ? [...seed.columns] : [1,2,3]);
	let arp = $state(seed?.arp ?? '');
	let lldp = $state(seed?.lldp ?? '');
	let excludeStatic = $state(seed?.exclude_static ?? false);
	let excluded = $state<string[]>([]);
	let accept = $state(false);
	let preview = $state.raw<Preview | null>(null);
	let error = $state('');
	let start = $state(0);
	let time = $state(seed ? localTime(seed.time) : '');
	function localTime(value: string) {
		const date = new Date(value);
		return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
	}
	const source = $derived({ raw, format, columns: [...columns], arp, lldp, exclude_static: excludeStatic });
	const problems = $derived(preview ? [...preview.problems, ...preview.warnings, ...preview.skipped] : []);
	const needsCheck = $derived(problems.length || preview?.duplicates || excluded.length);
	const kept = $derived.by(() => {
		const omitted = new Set(excluded);
		return preview?.entries.filter(e => !omitted.has(e[2])).length ?? 0;
	});

	$effect(() => {
		const body = { source, peers };
		const last = previous;
		preview = null;
		error = '';
		accept = false;
		start = 0;
		if (!body.source.raw.trim()) return;
		let stale = false;
		const timer = setTimeout(() => {
			void api.post<Preview>(base + '/preview', body).then(p => {
				if (stale) return;
				preview = p;
				excluded = last ? [...last.excluded] : p.ports.filter(p => p.suggest).map(p => p.port);
			}).catch((e: unknown) => { if (!stale) error = errorText(e); });
		}, 220);
		return () => { stale = true; clearTimeout(timer); };
	});

	$effect(() => {
		result = preview && kept && (!needsCheck || accept) ?
			{ ...source, excluded, format: preview.format, accepted: accept, time: time ? new Date(time).toISOString() : '' } : null;
	});
</script>

<section>
	<div class="bar">
		<strong>{label}</strong>
		<select class="input" aria-label={tr.mac.format(label)} bind:value={format}>
			{#each Object.entries(formats) as [id, name] (id)}<option value={id}>{name}</option>{/each}
		</select>
	</div>
	{#if raw.length > 100_000}
		<div class="large">
			<b>{raw.split('\n').length} {tr.mac.linesPasted}</b>
			<p class="s">{tr.mac.largeTableAllLinesAre}</p>
			<button class="btn out" onclick={() => raw = ''}>{tr.mac.clearInput}</button>
		</div>
	{:else}
		<textarea onpaste={paste} class="input paste" aria-label={tr.mac.macTable(label)} bind:value={raw} spellcheck="false" autocomplete="off"
		placeholder={tr.mac.pasteAMacTableOr}></textarea>
	{/if}
	{#if format === 'columns'}
		<p class="hint">{tr.mac.columnsCountFrom1Enter}</p>
		<div class="bar">
			{#each ['MAC','VLAN',tr.mac.port] as name,i (name)}
				<label>{name} <input class="input" type="number" min={i ? 0 : 1} bind:value={columns[i]} /></label>
			{/each}
		</div>
	{/if}
	<details>
		<summary>{tr.mac.arpLldpAndImportOptions}</summary>
		<label>{tr.mac.arpTable}<textarea class="input" bind:value={arp} spellcheck="false" placeholder={tr.mac.ipAndMacPerLine}></textarea></label>
		<label>{tr.mac.lldpNeighbours}<textarea class="input" bind:value={lldp} spellcheck="false" placeholder={tr.mac.localPortNeighbourAndRole}></textarea></label>
		<label>{tr.mac.timeOfCaptureEmptyFor} <input type="datetime-local" class="input" bind:value={time} /></label>
		<label><input type="checkbox" bind:checked={excludeStatic} /> {tr.mac.leaveOutStaticEntriesCan}</label>
	</details>
	{#if error}<p class="down">{error}</p>
	{:else if preview}
		<div class="info">
			<b>{formats[preview.format]}</b> {tr.mac.ofEntriesDuplicate(kept, preview.entries.length, preview.duplicates)}
		</div>
		{#if !kept}<p class="down">{tr.mac.noUsableEntriesCheckThe}</p>{/if}
		{#if problems.length}
			<details open>
				<summary class="warnc">{tr.mac.faultyExcludedNotes(preview.problems.length, preview.skipped.length, preview.warnings.length)}</summary>
				<div class="scroll">{problems.map(serverText).join('\n')}</div>
			</details>
		{/if}
		{#if preview.ports.length}
			<details open={!!excluded.length || preview.ports.some(p => p.suggest)}>
				<summary>{tr.mac.excludePorts(excluded.length)}</summary>
				<div class="scroll">
					{#each preview.ports as p (p.port)}
						<label><input type="checkbox" bind:group={excluded} value={p.port} onchange={() => accept = false} />
							{tr.mac.macsVlans(p.port, p.macs, p.vlans)}
							{#if p.suggest}<span class="warnc">{tr.mac.possibleUplink}</span>{/if}
							<small>{p.reasons.map(serverText).join(' · ')}</small>
						</label>
					{/each}
				</div>
				{#if excluded.length}<p class="hint">{tr.mac.excluded} {excluded.join(', ')}</p>{/if}
			</details>
		{/if}
		<details>
			<summary>{tr.mac.recognisedLines(preview.entries.length)}</summary>
			<div class="scroll">{preview.entries.slice(start,start + 100).map(e => e.join('  ')).join('\n')}</div>
			<button class="btn" disabled={!start} onclick={() => start -= 100}>{tr.common.back}</button>
			<button class="btn" disabled={start+100 >= preview.entries.length} onclick={() => start += 100}>{tr.mac.next}</button>
		</details>
		{#if needsCheck && kept}
			<label><input type="checkbox" bind:checked={accept} /> {tr.mac.confirmOmissionsAndPortSelection}</label>
		{/if}
	{:else if raw.trim()}<p class="hint">{tr.mac.checkingInput}</p>{/if}
</section>

<style>
	section { min-width: 0; display: grid; gap: 10px; align-content: start; }
	.bar { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 6px; }
	strong { font-size: 15px; font-weight: 550; }
	textarea.input { width: 100%; height: 76px; resize: vertical; font: 12px/1.6 var(--font); padding: 10px; }
	.large { padding: 18px; border: 1px solid var(--line-strong); border-radius: 6px; }
	textarea.paste { height: clamp(150px,23vh,260px); white-space: pre; }
	select { max-width: 100%; font-size: 12px; }
	input[type=number] { width: 60px; }
	label { display: block; margin: 6px 0; }
	.info { border-top: 1px solid var(--line); padding-top: 10px; }
	.scroll { overflow: auto; max-height: 170px; white-space: pre-wrap; background: var(--surface-2); margin-top: 6px; padding: 6px 10px; font: 12px/1.6 var(--font); }
	small { display: block; color: var(--soft); }
</style>
