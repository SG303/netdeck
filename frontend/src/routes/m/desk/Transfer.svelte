<script lang="ts">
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
				error = 'Die ZIP-Datei ist grösser als 50 MB.';
				return;
			}
			const result = zip
				? await api.post<Preview>(base + '/import', { archive: await readBase64(zip) })
				: await api.post<Export>(base + '/export');
			if (current !== generation) discard(result.id);
			else if ('entries' in result) snapshot = result;
			else preview = result;
		} catch (e) {
			if (current === generation) error = e instanceof ApiError ? e.message : 'Datei konnte nicht verarbeitet werden.';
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
			toast(`Importiert: ${result.imported} Einträge`);
			if (current === generation) {
				preview = undefined;
				snapshot = undefined;
				open = false;
			}
		} catch (e) {
			if (current !== generation) return;
			error = e instanceof ApiError ? e.message : 'Übertragung fehlgeschlagen.';
			preview = undefined;
			snapshot = undefined;
		} finally {
			if (current === generation) busy = false;
		}
	}

	async function copy() {
		try {
			await navigator.clipboard.writeText(instructions);
			toast('Anleitung kopiert');
		} catch {
			manual = true;
		}
	}
</script>

<button type="button" class="btn out" onclick={() => start(true)}><Icon name="upload" />Importieren</button>
<button type="button" class="btn out" onclick={() => start(false)}><Icon name="download" />Exportieren</button>

<Dialog bind:open title={importing ? 'Desk importieren' : 'Desk exportieren'}>
	{#if importing}
		<p>Wähle eine ZIP-Datei bis 50 MB. Desk prüft sie zuerst. Bestehende Einträge bleiben erhalten.</p>
		<label class="picker">
			<span class="btn out"><Icon name="upload" />ZIP wählen</span>
			<span>{file || 'Keine Datei gewählt'}</span>
			<input type="file" accept=".zip,application/zip" aria-label="ZIP wählen" disabled={busy}
				onchange={(event) => {
					const input = event.currentTarget;
					const zip = input.files?.[0];
					input.value = '';
					if (zip) void prepare(zip);
				}} />
		</label>
		{#if preview}
			<h4>Vorschau · {preview.native ? 'Desk-ZIP' : 'Konvertierung'}</h4>
			<div class="issues">
				{#each preview.errors as problem, i (i)}<p class="error">{problem}</p>{/each}
				{#each preview.conflicts as conflict, i (i)}<p class="warnc">{conflict}</p>{/each}
				{#each preview.warnings as warning, i (i)}<p>{warning}</p>{/each}
			</div>
			{#if preview.errors.length}
				<p class="error">Bitte korrigiere die Dateien und wähle das ZIP erneut.</p>
			{:else}
				<dl>
					<dt>Neue Einträge</dt><dd>{preview.new}</dd>
					<dt>Zugehörige Bilder</dt><dd>{preview.images}</dd>
					<dt>Identisch, übersprungen</dt><dd>{preview.identical}</dd>
					<dt>Konflikte, übersprungen</dt><dd>{preview.conflicts.length}</dd>
				</dl>
			{/if}
		{:else}
			<div class="help">
				<h4>Notizen aus anderen Apps</h4>
				<p>Die englische Anleitung beschreibt das ZIP-Format für die Konvertierung. Bei Cloud-KI verlassen Kundendaten deinen Rechner.</p>
				<button class="btn out" type="button" onclick={copy}><Icon name="clipboard" />Anleitung kopieren</button>
				{#if manual}
					<textarea readonly aria-label="Anleitung zum manuellen Kopieren" onfocus={(e) => e.currentTarget.select()} value={instructions}></textarea>
				{/if}
			</div>
		{/if}
	{:else if snapshot}
		<p>Alle Notizen, Tasks und Tagesnotizen mit ihren Bildern als Markdown-ZIP herunterladen. Filter haben keinen Einfluss.</p>
		<div class="issues">
			{#each snapshot.warnings as warning, i (i)}<p class="warnc">{warning}</p>{/each}
		</div>
		{#if snapshot.sketches}
			<p class="warnc">
				{snapshot.sketches === 1 ? '1 Skizze ist' : `${snapshot.sketches} Skizzen sind`} nicht enthalten. Im ZIP
				bleiben nur die Links dazu.
			</p>
		{/if}
		<dl>
			<dt>Einträge</dt><dd>{snapshot.entries}</dd>
			<dt>Bilder</dt><dd>{snapshot.images}</dd>
			<dt>ZIP-Grösse</dt><dd>{(snapshot.size / 1024).toLocaleString(locale(), { maximumFractionDigits: 1 })} KB</dd>
		</dl>
		<p>Für eine vollständige Wiederherstellung verwende die netdeck-Sicherung.</p>
	{/if}
	{#if error}<p class="error" role="alert">{error}</p>{/if}
	{#if busy}<p role="status">{preview ? 'Import läuft …' : importing ? 'ZIP wird geprüft …' : 'ZIP wird erstellt …'}</p>{/if}
	{#snippet actions()}
		<button type="button" class="btn out" disabled={busy && !!preview} onclick={() => (open = false)}>Abbrechen</button>
		{#if importing}
			<button type="button" class="btn pri" disabled={busy || !preview?.id || !preview.new} onclick={confirm}>Jetzt importieren</button>
		{:else if snapshot}
			<a class="btn pri" href={`${base}/export/${snapshot.id}`} download
				onclick={() => { snapshot = undefined; open = false; }}>ZIP herunterladen</a>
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
