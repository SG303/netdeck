<script lang="ts">
	import { api, ApiError } from '../api';
	import type { ParsePreview } from '../types';
	import Icon from './Icon.svelte';

	type Format = 'paste' | 'csv' | 'sshawk';

	let {
		sessionId = null,
		existing = 0,
		max = 1024,
		format = $bindable<Format>('paste'),
		content = $bindable(''),
		preview = $bindable<ParsePreview | null>(null)
	}: {
		sessionId?: number | null;
		existing?: number;
		max?: number;
		format?: Format;
		content?: string;
		preview?: ParsePreview | null;
	} = $props();

	const MAX_FILE = 1_000_000;
	let pasted = $state('');
	let fileName = $state('');
	let fileContent = $state('');
	let error = $state('');
	let dragOver = $state(false);
	let fileInput = $state<HTMLInputElement>();

	const tabs: { id: Format; label: string }[] = [
		{ id: 'paste', label: 'Einfügen' },
		{ id: 'csv', label: 'CSV-Datei' },
		{ id: 'sshawk', label: 'sshawk-JSON' }
	];

	$effect(() => {
		content = format === 'paste' ? pasted : fileContent;
	});

	// Validate on the server (debounced); the same parser runs again on create.
	$effect(() => {
		const body = { format, content, session_id: sessionId };
		if (!content.trim()) {
			preview = null;
			error = '';
			return;
		}
		const check = async () => {
			try {
				preview = await api.post<ParsePreview>('/api/m/ping/parse', body);
				error = '';
			} catch (e) {
				preview = null;
				error = e instanceof ApiError ? e.message : 'Prüfung fehlgeschlagen.';
			}
		};
		const timer = setTimeout(() => void check(), 250);
		return () => clearTimeout(timer);
	});

	function selectTab(id: Format) {
		if (id !== format) {
			fileName = '';
			fileContent = '';
		}
		format = id;
	}

	async function readFile(file: File | undefined) {
		if (!file) return;
		if (file.size > MAX_FILE) {
			error = 'Die Datei ist zu gross (höchstens 1 MB).';
			return;
		}
		if (format === 'paste') format = file.name.toLowerCase().endsWith('.json') ? 'sshawk' : 'csv';
		fileName = file.name;
		fileContent = await file.text();
	}

	function onDrop(event: DragEvent) {
		event.preventDefault();
		dragOver = false;
		void readFile(event.dataTransfer?.files[0]);
	}

	const total = $derived(existing + (preview?.ready ?? 0));
</script>

<div class="imp">
	<div class="tbar">
		{#each tabs as tab (tab.id)}
			<button type="button" class="vt" class:on={format === tab.id} onclick={() => selectTab(tab.id)}>
				{tab.label}
			</button>
		{/each}
		<div class="spacer"></div>
		<span class="hint" class:down={total > max}>{total} von {max} Zielen pro Sitzung</span>
	</div>
	<div class="ib">
		<div class="paste">
			{#if format === 'paste'}
				<label class="hint" for="paste-targets">
					Eine Zeile pro Ziel: Adresse, optional Name und TCP-Port. Bereiche wie 192.0.2.10-50 und
					Netze bis /22 gehen auch.
				</label>
				<textarea
					id="paste-targets"
					class="ta"
					bind:value={pasted}
					spellcheck="false"
					placeholder="192.0.2.2 SW-2OG-01&#10;192.0.2.57 Zeiterfassung 4370&#10;192.0.2.80-90 AP-2OG-"
				></textarea>
			{:else if format === 'csv'}
				<p class="hint">
					Spalten Adresse, Name und Port, getrennt mit Komma, Semikolon oder Tab. Eine Kopfzeile
					(z. B. «IP;Name;Port») wird erkannt.
				</p>
			{:else}
				<p class="hint">Ergebnisdatei von sshawk (JSON). Übernommen werden Adresse und Hostname jedes Geräts.</p>
			{/if}
			<button
				type="button"
				class="drop"
				class:over={dragOver}
				ondragover={(e) => {
					e.preventDefault();
					dragOver = true;
				}}
				ondragleave={() => (dragOver = false)}
				ondrop={onDrop}
				onclick={() => fileInput?.click()}
			>
				<Icon name="upload" />
				{fileName || 'Datei hierher ziehen oder auswählen'}
			</button>
			<input
				bind:this={fileInput}
				type="file"
				accept={format === 'sshawk' ? '.json,application/json' : '.csv,.txt,.json,text/csv,text/plain'}
				hidden
				onchange={(e) => readFile(e.currentTarget.files?.[0])}
			/>
		</div>
		<div class="prev">
			{#if error}
				<div class="psum"><span class="down">{error}</span></div>
			{:else if preview}
				<div class="psum">
					<b>{preview.ready} {preview.ready === 1 ? 'Ziel' : 'Ziele'} bereit</b>
					{#if preview.invalid}<span class="down">{preview.invalid} ungültig</span>{/if}
					{#if preview.duplicates}<span class="warnc">{preview.duplicates} doppelt</span>{/if}
				</div>
				<div class="prow head"><span>Zeile</span><span>Prüfung</span><span>Adresse</span><span>Name</span><span>Methode</span></div>
				<!-- svelte-ignore a11y_no_noninteractive_tabindex (scrolls, so the keyboard has to reach it) -->
				<div class="plist" role="region" aria-label="Geprüfte Zeilen" tabindex="0">
					{#each preview.rows as row (row.line)}
						<div class="prow">
							<span class="q">{row.line}</span>
							<span
								class="chk"
								class:bad={row.status === 'invalid'}
								class:warn={row.status === 'duplicate'}
								class:info={row.status === 'range'}
								title={row.message}
							>
								<span
									class="p"
									class:down={row.status === 'invalid'}
									class:warn={row.status === 'duplicate'}
									class:info={row.status === 'range'}
									class:up={row.status === 'ok'}
								></span>{row.message}
							</span>
							<span title={row.address}>{row.address}</span>
							<span class="s" title={row.name}>{row.name}</span>
							<span class="q">{row.method || '–'}</span>
						</div>
					{/each}
				</div>
			{:else}
				<div class="psum"><span>Noch keine Ziele</span></div>
				<p class="empty">Die Prüfung erscheint hier, sobald Ziele eingegeben sind.</p>
			{/if}
		</div>
	</div>
</div>

<style>
	.imp {
		display: flex;
		flex-direction: column;
		min-height: 0;
		flex: 1;
	}
	.imp .tbar {
		padding-left: 20px;
	}
	.imp {
		container: import / inline-size;
	}
	.ib {
		flex: 1;
		display: grid;
		grid-template-columns: 290px 1fr;
		min-height: 0;
	}
	.paste {
		padding: 16px 20px;
		border-right: 1px solid var(--line);
		display: flex;
		flex-direction: column;
		gap: 10px;
		min-height: 0;
	}
	.ta {
		font-size: 12.5px;
		flex: 1;
		min-height: 160px;
		background: var(--field);
		border: 1px solid var(--line-strong);
		border-radius: 6px;
		padding: 10px 12px;
		line-height: 1.8;
		white-space: pre;
		color: var(--ink);
		resize: none;
		outline: none;
	}
	.ta:focus {
		border-color: var(--accent);
	}
	.drop {
		border: 1px dashed var(--line-strong);
		border-radius: 6px;
		padding: 10px 12px;
		color: var(--soft);
		display: flex;
		gap: 8px;
		align-items: center;
		text-align: left;
	}
	.drop.over,
	.drop:hover {
		border-color: var(--accent);
		color: var(--ink);
	}
	.prev {
		display: flex;
		flex-direction: column;
		min-height: 0;
		min-width: 0;
	}
	.plist {
		overflow: auto;
		flex: 1;
	}
	.psum {
		height: 40px;
		flex: none;
		display: flex;
		align-items: center;
		gap: 18px;
		padding: 0 20px;
		border-bottom: 1px solid var(--line);
		color: var(--soft);
	}
	.psum b {
		color: var(--ink);
		font-weight: 500;
	}
	.prow {
		height: 36px;
		display: grid;
		grid-template-columns: 36px 200px 106px minmax(0, 1fr) 56px;
		gap: 10px;
		align-items: center;
		padding: 0 20px;
		border-bottom: 1px solid var(--line);
	}
	.prow > span {
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.prow.head {
		height: 30px;
		color: var(--soft);
		font-size: 12px;
		flex: none;
	}
	.chk {
		display: flex;
		align-items: center;
		gap: 8px;
		color: var(--soft);
	}
	.chk.info {
		color: var(--accent);
		font-weight: 500;
	}
	.chk.bad {
		color: var(--critical);
		font-weight: 500;
	}
	.chk.warn {
		color: var(--warn);
		font-weight: 500;
	}
	.empty {
		padding: 24px 20px;
		text-align: left;
	}
	@container import (max-width: 800px) {
		.ib {
			grid-template-columns: minmax(0, 1fr);
			overflow: auto;
		}
		.paste {
			border-right: 0;
			border-bottom: 1px solid var(--line);
		}
		.plist {
			overflow: visible;
		}
	}
</style>
