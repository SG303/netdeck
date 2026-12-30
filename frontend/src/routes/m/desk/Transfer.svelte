<script lang="ts">
	import { locale, tr } from '#lib/i18n/index.svelte.ts';
	import { serverText } from '#lib/i18n/messages.ts';
	import { onDestroy } from 'svelte';
	import { api, ApiError } from '#lib/api.ts';
	import Dialog from '#lib/components/Dialog.svelte';
	import Icon from '#lib/components/Icon.svelte';
	import { toast } from '#lib/toast.svelte.ts';
	import instructions from '../../../../../docs/desk-format.md?raw';
	import { readBase64 } from './file';
	import { CLIENT } from './model';

	interface Preview {
		id?: string;
		native: boolean;
		new: number;
		identical: number;
		images: number;
		errors: string[];
		conflicts: string[];
		warnings: string[];
	}

	interface Export {
		id: string;
		entries: number;
		images: number;
		sketches: number;
		size: number;
		warnings: string[];
	}

	const base = '/api/m/desk';
	let open = $state(false);
	let importing = $state(false);
	let busy = $state(false);
	let error = $state('');
	let file = $state('');
	let preview = $state.raw<Preview>();
	let snapshot = $state.raw<Export>();
	let manual = $state(false);
	let generation = 0;

	function discard(id?: string) {
		if (id) void api.del(`${base}/transfer/${id}`).catch(() => {
			// Offline or unloading: the server expires the preview automatically.
		});
	}

	function reset() {
		generation++;
		discard(preview?.id ?? snapshot?.id);
		preview = undefined;
		snapshot = undefined;
		error = '';
		manual = false;
		file = '';
		busy = false;
	}

	onDestroy(reset);
	$effect(() => {
		if (!open && (busy || preview || snapshot)) reset();
	});

	function start(upload: boolean) {
		reset();
		importing = upload;
		open = true;
		if (!upload) void prepare();
	}

	async function prepare(zip?: File) {
		reset();
		const current = generation;
		file = zip?.name ?? '';
		busy = true;
		try {
			if (zip && zip.size > 50 * 1024 * 1024) {
				error = tr.desk.theZipFileIsLarger;
				return;
			}
			const result = zip
				? await api.post<Preview>(base + '/import', { archive: await readBase64(zip) })
				: await api.post<Export>(base + '/export');
			if (current !== generation) discard(result.id);
			else if ('entries' in result) snapshot = result;
			else preview = result;
		} catch (e) {
			if (current === generation) error = e instanceof ApiError ? e.message : tr.desk.theFileCouldNotBeProcessed;
		} finally {
			if (current === generation) busy = false;
		}
	}

	async function confirm() {
		if (!preview?.id) return;
		const current = generation;
		busy = true;
		try {
			const result = await api.post<{ imported: number }>(`${base}/import/${preview.id}`, { client: CLIENT });
			toast(tr.desk.importedEntries(result.imported));
			if (current === generation) {
				preview = undefined;
				snapshot = undefined;
				open = false;
			}
		} catch (e) {
			if (current !== generation) return;
			error = e instanceof ApiError ? e.message : tr.desk.transferFailed;
			preview = undefined;
			snapshot = undefined;
		} finally {
			if (current === generation) busy = false;
		}
	}

	async function copy() {
		try {
			await navigator.clipboard.writeText(instructions);
			toast(tr.desk.instructionsCopied);
		} catch {
			manual = true;
		}
	}

	/** Errors of a file are "<name>: <message>". */
	function fileText(problem: string): string {
		const at = problem.indexOf(': ') + 2;
		const whole = serverText(problem);
		return whole === problem ? problem.slice(0, at) + serverText(problem.slice(at)) : whole;
	}
</script>

<button type="button" class="btn out" onclick={() => start(true)}><Icon name="upload" />{tr.common.import}</button>
<button type="button" class="btn out" onclick={() => start(false)}><Icon name="download" />{tr.common.export}</button>

<Dialog bind:open title={importing ? tr.desk.importIntoDesk : tr.desk.exportFromDesk}>
	{#if importing}
		<p>{tr.desk.chooseAZipFileUp}</p>
		<label class="picker">
			<span class="btn out"><Icon name="upload" />{tr.desk.chooseZip}</span>
			<span>{file || tr.desk.noFileChosen}</span>
			<input type="file" accept=".zip,application/zip" aria-label={tr.desk.chooseZip} disabled={busy}
				onchange={(event) => {
					const input = event.currentTarget;
					const zip = input.files?.[0];
					input.value = '';
					if (zip) void prepare(zip);
				}} />
		</label>
		{#if preview}
			<h4>{tr.desk.preview} {preview.native ? tr.desk.deskZip : tr.desk.conversion}</h4>
			<div class="issues">
				{#each preview.errors as problem, i (i)}<p class="error">{fileText(problem)}</p>{/each}
				{#each preview.conflicts as conflict, i (i)}<p class="warnc">{serverText(conflict)}</p>{/each}
				{#each preview.warnings as warning, i (i)}<p>{serverText(warning)}</p>{/each}
			</div>
			{#if preview.errors.length}
				<p class="error">{tr.desk.pleaseCorrectTheFilesAnd}</p>
			{:else}
				<dl>
					<dt>{tr.desk.newEntries}</dt><dd>{preview.new}</dd>
					<dt>{tr.desk.relatedImages}</dt><dd>{preview.images}</dd>
					<dt>{tr.desk.identicalSkipped}</dt><dd>{preview.identical}</dd>
					<dt>{tr.desk.conflictsSkipped}</dt><dd>{preview.conflicts.length}</dd>
				</dl>
			{/if}
		{:else}
			<div class="help">
				<h4>{tr.desk.notesFromOtherApps}</h4>
				<p>{tr.desk.theInstructionsDescribeTheZip}</p>
				<button class="btn out" type="button" onclick={copy}><Icon name="clipboard" />{tr.desk.copyInstructions}</button>
				{#if manual}
					<textarea readonly aria-label={tr.desk.instructionsForCopyingByHand} onfocus={(e) => e.currentTarget.select()} value={instructions}></textarea>
				{/if}
			</div>
		{/if}
	{:else if snapshot}
		<p>{tr.desk.downloadAllNotesTasksAnd}</p>
		<div class="issues">
			{#each snapshot.warnings as warning, i (i)}<p class="warnc">{serverText(warning)}</p>{/each}
		</div>
		{#if snapshot.sketches}
			<p class="warnc">
				{snapshot.sketches === 1 ? tr.desk.n1SketchIs : tr.desk.sketchesAre(snapshot.sketches)} {tr.desk.notIncludedTheZipOnly}
			</p>
		{/if}
		<dl>
			<dt>{tr.desk.entries2}</dt><dd>{snapshot.entries}</dd>
			<dt>{tr.desk.images}</dt><dd>{snapshot.images}</dd>
			<dt>{tr.desk.zipSize}</dt><dd>{(snapshot.size / 1024).toLocaleString(locale(), { maximumFractionDigits: 1 })} KB</dd>
		</dl>
		<p>{tr.desk.useTheNetdeckBackupFor}</p>
	{/if}
	{#if error}<p class="error" role="alert">{error}</p>{/if}
	{#if busy}<p role="status">{preview ? tr.common.importing : importing ? tr.desk.checkingZip : tr.desk.creatingZip}</p>{/if}
	{#snippet actions()}
		<button type="button" class="btn out" disabled={busy && !!preview} onclick={() => (open = false)}>{tr.common.cancel}</button>
		{#if importing}
			<button type="button" class="btn pri" disabled={busy || !preview?.id || !preview.new} onclick={confirm}>{tr.desk.importNow}</button>
		{:else if snapshot}
			<a class="btn pri" href={`${base}/export/${snapshot.id}`} download
				onclick={() => { snapshot = undefined; open = false; }}>{tr.desk.downloadZip}</a>
		{/if}
	{/snippet}
</Dialog>

<style>
	.picker, .help, dl { margin-top: 14px; }
	.picker { position: relative; display: flex; gap: 10px; align-items: center; }
	.picker span:last-of-type { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
	.picker input { position: absolute; inset: 0; opacity: 0; width: 100%; cursor: pointer; }
	.picker:focus-within .btn { outline: 2px solid var(--accent); }
	h4 { color: var(--ink); margin: 14px 0 4px; }
	.help, dl { border-top: 1px solid var(--line); }
	.help p, dl { margin-bottom: 10px; }
	.issues { max-height: 28vh; overflow: auto; overflow-wrap: anywhere; }
	.issues p, .error { margin-top: 6px; }
	.error { color: var(--critical); }
	dl { display: grid; grid-template-columns: 1fr auto; padding-top: 10px; gap: 4px; }
	dd { text-align: right; font-weight: 550; color: var(--ink); }
	textarea { margin-top: 8px; width: 100%; height: 100px; }
</style>
