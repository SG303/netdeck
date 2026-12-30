<script lang="ts">
	import { onMount } from 'svelte';
	import { api, ApiError } from '#lib/api.ts';
	import Dialog from '#lib/components/Dialog.svelte';
	import Icon from '#lib/components/Icon.svelte';
	import ReportBrand from '#lib/components/ReportBrand.svelte';
	import DeskSettings from '../m/desk/Settings.svelte';
	import AgentAccess from './AgentAccess.svelte';
	import PageHeader from '#lib/components/PageHeader.svelte';
	import Switch from '#lib/components/Switch.svelte';
	import { toast } from '#lib/toast.svelte.ts';
	import { subscribe } from '#lib/events.svelte.ts';
	import { dayTime, size } from '#lib/format.ts';
	import { setTitle } from '#lib/title.svelte.ts';
	import type { BackupInfo, SystemInfo } from '#lib/types.ts';
	import { applyTheme, saveUi, ui, type Theme } from '#lib/ui.svelte.ts';

	let system = $state<SystemInfo | null>(null);
	let backups = $state<BackupInfo[]>([]);
	let location = $state('');
	let locationError = $state('');
	let backupBusy = $state(false);
	let restoring = $state<BackupInfo | null>(null);
	let restoreOpen = $state(false);
	let restoreError = $state('');

	async function load() {
		[system, backups] = await Promise.all([
			api.get<SystemInfo>('/api/system'),
			api.get<BackupInfo[]>('/api/backups')
		]);
		location = system.backup.second_location;
	}

	onMount(() => {
		setTitle('Einstellungen – netdeck');
		void load();
		return subscribe(['core.backups'], () => void load());
	});

	function setTheme(theme: Theme) {
		ui.theme = theme;
		saveUi();
		applyTheme();
	}

	async function setAutostart(enabled: boolean) {
		try {
			await api.put('/api/system/autostart', { enabled });
			toast(enabled ? 'Autostart eingerichtet' : 'Autostart entfernt');
		} catch (e) {
			toast(e instanceof ApiError ? e.message : 'Fehlgeschlagen');
		}
		await load();
	}

	async function backupNow() {
		backupBusy = true;
		try {
			const made = await api.post<{ second_failed: boolean }>('/api/backups');
			toast(made.second_failed ? 'Sicherung erstellt, zweiter Ort fehlgeschlagen' : 'Sicherung erstellt');
			await load();
		} catch (e) {
			toast(e instanceof ApiError ? e.message : 'Sicherung fehlgeschlagen');
			await load().catch(() => {});
		} finally {
			backupBusy = false;
		}
	}

	async function saveLocation() {
		locationError = '';
		try {
			const result = await api.put<{ second_location: string }>('/api/settings/backup', {
				second_location: location
			});
			location = result.second_location;
			toast(location ? 'Zweiter Sicherungsort übernommen' : 'Zweiter Sicherungsort entfernt');
			await load();
		} catch (e) {
			locationError = e instanceof ApiError ? e.message : 'Fehlgeschlagen';
		}
	}

	async function restore() {
		if (!restoring) return;
		restoreError = '';
		try {
			await api.post('/api/backups/restore', { name: restoring.name });
			restoreOpen = false;
			window.location.reload();
		} catch (e) {
			restoreError = e instanceof ApiError ? e.message : 'Wiederherstellung fehlgeschlagen';
		}
	}

	async function copy(text: string) {
		try {
			await navigator.clipboard.writeText(text);
			toast('Pfad kopiert');
		} catch {
			toast('Kopieren nicht möglich');
		}
	}

	const KIND: Record<string, string> = {
		daily: 'täglich',
		manual: 'manuell',
		migration: 'vor einer Aktualisierung',
		restore: 'vor einer Wiederherstellung'
	};
	const themes: { id: Theme; label: string }[] = [
		{ id: 'system', label: 'System' },
		{ id: 'light', label: 'Hell' },
		{ id: 'dark', label: 'Dunkel' }
	];
	const last = $derived(system?.backup.last ?? null);
	const failed = $derived(system?.backup.failed ?? null);
	const second = $derived(system?.backup.second ?? null);
</script>

<PageHeader>
	{#snippet crumbs()}<h1>Einstellungen</h1>{/snippet}
</PageHeader>

<div class="page">
	<div class="wrap">
		<section class="blk first">
			<h2>Allgemein</h2>
			<div class="rows">
				<div class="set">
					<div><div class="l">Darstellung</div><div class="d">Folgt sonst der Systemeinstellung.</div></div>
					<div class="seg" role="radiogroup" aria-label="Darstellung">
						{#each themes as t (t.id)}
							<button type="button" role="radio" aria-checked={ui.theme === t.id} class:on={ui.theme === t.id} onclick={() => setTheme(t.id)}>{t.label}</button>
						{/each}
					</div>
				</div>
				<div class="set">
					<div>
						<div class="l">Beim Anmelden starten</div>
						<div class="d">
							{system?.autostart.supported
								? 'Legt einen Eintrag im Autostart-Ordner an.'
								: 'Nur unter Windows und Linux verfügbar.'}
						</div>
					</div>
					{#if system}
						<Switch
							checked={system.autostart.enabled}
							label="Beim Anmelden starten"
							disabled={!system.autostart.supported}
							onchange={setAutostart}
						/>
					{/if}
				</div>
			</div>
		</section>

		<section class="blk">
			<h2>Optionale Berichtsvorlage</h2>
			<p class="s">Gilt für neue MAC-Vergleiche, Migrationen und laufende Bestandesaufnahmen. Für neutrale Berichte alle Felder leer lassen.</p>
			<ReportBrand defaults />
		</section>

		<section class="blk">
			<h2>Desk</h2>
			<DeskSettings />
		</section>

		<section class="blk">
			<h2>KI-Agenten</h2>
			{#if system}<AgentAccess enabled={system.agent.enabled} write={system.agent.write} url={system.agent.url} />{/if}
		</section>

		<section class="blk" id="backups">
			<h2>Sicherungen</h2>
			<div class="rows">
				<div class="set">
					<div>
						<div class="l">Letzte Sicherung</div>
						<div class="d">
							{#if last}<span class="okc">{last.checked ? 'Erfolgreich und geprüft' : 'Erfolgreich'}</span>, {dayTime(last.created_at)}.{:else}Noch keine Sicherung.{/if}
							Die letzten {system?.backup.keep ?? 14} täglichen und {system?.backup.keep ?? 14} übrigen werden behalten.
						</div>
					</div>
					<button type="button" class="btn out" disabled={backupBusy} onclick={backupNow}>Jetzt sichern</button>
					{#if failed}
						<div class="err"><Icon name="alert" /><span>Fehlgeschlagen {dayTime(failed.at)} ({KIND[failed.kind] ?? failed.kind}): {failed.message}</span></div>
					{/if}
				</div>
				<div class="set">
					<div>
						<div class="l">Zweiter Sicherungsort</div>
						<div class="d">
							Zum Beispiel ein externes Laufwerk. Leer lassen, um ihn zu entfernen.
							{#if system?.backup.second_location}{second?.copied_at ? `Zuletzt kopiert ${dayTime(second.copied_at)}.` : 'Noch keine Kopie an diesem Ort.'}{/if}
						</div>
					</div>
					<form class="loc" onsubmit={(e) => { e.preventDefault(); void saveLocation(); }}>
						<input class="input" class:bad={!!locationError} bind:value={location} placeholder="D:\netdeck-Sicherungen" aria-label="Zweiter Sicherungsort" />
						<button type="submit" class="btn out">Übernehmen</button>
					</form>
					{#if locationError}
						<div class="err" role="alert"><Icon name="alert" />{locationError}</div>
					{:else if second?.message}
						<div class="err"><Icon name="alert" /><span>Kopie fehlgeschlagen {dayTime(second.failed_at)}: {second.message}</span></div>
					{/if}
				</div>
				{#each backups as b (b.name)}
					<div class="bk">
						<span>{dayTime(b.created_at)}</span>
						<span class="q">{KIND[b.kind] ?? b.kind}</span>
						<span class="tr q">{size(b.size)}</span>
						<span class="tr">
							{#if b.damaged}
								<span class="down" title="Die Datenbank war schon beim Sichern beschädigt.">Datenbank beschädigt</span>
							{:else if b.incomplete}
								<span class="down" title="Beim Sichern fehlten bereits lokale Fotos.">Unvollständig · Fotos fehlen</span>
							{:else}
								<button type="button" class="btn" onclick={() => { restoring = b; restoreError = ''; restoreOpen = true; }}>Wiederherstellen…</button>
							{/if}
						</span>
					</div>
				{/each}
			</div>
			<p class="hint note">
				Die Eingaben im Bandbreitenrechner bleiben im Browser gespeichert und sind nicht Teil der Sicherung.
			</p>
		</section>

		<section class="blk">
			<h2>Info</h2>
			<div class="rows">
				<div class="set"><div class="l">Version</div><span class="val">{system?.version ?? ''}</span></div>
				<div class="set">
					<div class="l">Datenordner</div>
					<span class="val">
						{system?.data_dir_display ?? ''}
						<button type="button" class="btn sq" title="Pfad kopieren" aria-label="Pfad kopieren" onclick={() => system && copy(system.data_dir)}><Icon name="copy" /></button>
						{#if system?.autostart.supported}
							<button type="button" class="btn sq" title="Im Dateimanager öffnen" aria-label="Im Dateimanager öffnen" onclick={() => api.post('/api/system/open-data-dir')}><Icon name="folder" /></button>
						{/if}
					</span>
				</div>
				<div class="set">
					<div class="l">Protokolldatei</div>
					<span class="val path">{system?.log_file ?? ''}</span>
				</div>
			</div>
		</section>
	</div>
</div>

<Dialog bind:open={restoreOpen} title="Sicherung wiederherstellen?">
	Alle Sitzungen und Einstellungen werden auf den Stand vom {dayTime(restoring?.created_at)} zurückgesetzt.
	Laufende Sitzungen werden dafür kurz angehalten. Vorher legt netdeck eine Sicherung des jetzigen Stands an.
	{#if restoreError}<p class="down">{restoreError}</p>{/if}
	{#snippet actions()}
		<button type="button" class="btn out" onclick={() => (restoreOpen = false)}>Abbrechen</button>
		<button type="button" class="btn pri" onclick={restore}>Wiederherstellen</button>
	{/snippet}
</Dialog>

<style>
	.wrap {
		padding-top: 32px;
	}
	.first {
		margin-top: 24px;
	}
	.set {
		display: grid;
		grid-template-columns: minmax(0, 1fr) auto;
		gap: 16px;
		align-items: center;
		min-height: 56px;
		padding: 10px 0;
		border-bottom: 1px solid var(--line);
	}
	.l {
		font-weight: 500;
	}
	.d {
		color: var(--soft);
		margin-top: 2px;
	}
	.val {
		display: flex;
		align-items: center;
		gap: 6px;
		color: var(--soft);
	}
	.path {
		font-size: 12px;
		word-break: break-all;
	}
	.seg {
		display: inline-flex;
		border: 1px solid var(--line-strong);
		border-radius: 6px;
		padding: 2px;
		gap: 2px;
	}
	.seg button {
		padding: 2px 10px;
		border-radius: 4px;
		color: var(--soft);
		font-weight: 500;
		line-height: 20px;
	}
	.seg button.on {
		background: var(--surface-2);
		color: var(--ink);
		box-shadow: inset 0 -3px 0 var(--accent);
		border-radius: 4px 4px 0 0;
	}
	.loc {
		display: flex;
		gap: 8px;
	}
	.loc .input {
		width: 250px;
	}
	.err {
		grid-column: 1 / -1;
		display: flex;
		gap: 8px;
		color: var(--critical);
		margin-top: -2px;
		min-width: 0;
		overflow-wrap: anywhere;
	}
	.err :global(.i) {
		width: 15px;
		height: 15px;
		margin-top: 1px;
	}
	.bk {
		display: grid;
		grid-template-columns: 170px minmax(0, 1fr) 70px 150px;
		gap: 12px;
		align-items: center;
		height: 40px;
		border-bottom: 1px solid var(--line);
	}
	.note {
		margin-top: 10px;
	}
</style>
