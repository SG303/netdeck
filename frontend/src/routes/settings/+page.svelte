<script lang="ts">
	import { LANGUAGES, language, setLanguage, tr } from '#lib/i18n/index.svelte.ts';
	import { serverText } from '#lib/i18n/messages.ts';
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
		setTitle(() => tr.settings.settingsNetdeck);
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
			toast(enabled ? tr.settings.autostartSetUp : tr.settings.autostartRemoved);
		} catch (e) {
			toast(e instanceof ApiError ? e.message : tr.common.failed);
		}
		await load();
	}

	async function backupNow() {
		backupBusy = true;
		try {
			const made = await api.post<{ second_failed: boolean }>('/api/backups');
			toast(made.second_failed ? tr.settings.backupCreatedSecondLocationFailed : tr.settings.backupCreated);
			await load();
		} catch (e) {
			toast(e instanceof ApiError ? e.message : tr.settings.backupFailed);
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
			toast(location ? tr.settings.secondBackupLocationSaved : tr.settings.secondBackupLocationRemoved);
			await load();
		} catch (e) {
			locationError = e instanceof ApiError ? e.message : tr.common.failed;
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
			restoreError = e instanceof ApiError ? e.message : tr.settings.restoringFailed;
		}
	}

	async function copy(text: string) {
		try {
			await navigator.clipboard.writeText(text);
			toast(tr.settings.pathCopied);
		} catch {
			toast(tr.common.copyingIsNotPossible);
		}
	}

	const KIND = $derived<Record<string, string>>({
		daily: tr.settings.daily,
		manual: tr.settings.manual,
		migration: tr.settings.beforeAnUpdate,
		restore: tr.settings.beforeARestore
	});
	const themes = $derived<{ id: Theme; label: string }[]>([
		{ id: 'system', label: tr.settings.system },
		{ id: 'light', label: tr.settings.light },
		{ id: 'dark', label: tr.settings.dark }
	]);
	const last = $derived(system?.backup.last ?? null);
	const failed = $derived(system?.backup.failed ?? null);
	const second = $derived(system?.backup.second ?? null);
</script>

<PageHeader>
	{#snippet crumbs()}<h1>{tr.common.settings}</h1>{/snippet}
</PageHeader>

<div class="page">
	<div class="wrap">
		<section class="blk first">
			<h2>{tr.common.general}</h2>
			<div class="rows">
				<div class="set">
					<div><div class="l">{tr.settings.appearance}</div><div class="d">{tr.settings.otherwiseFollowsTheSystemSetting}</div></div>
					<div class="seg" role="radiogroup" aria-label={tr.settings.appearance}>
						{#each themes as t (t.id)}
							<button type="button" role="radio" aria-checked={ui.theme === t.id} class:on={ui.theme === t.id} onclick={() => setTheme(t.id)}>{t.label}</button>
						{/each}
					</div>
				</div>
				<div class="set">
					<div><div class="l">{tr.settings.language}</div><div class="d">{tr.settings.languageHint}</div></div>
					<div class="seg" role="radiogroup" aria-label={tr.settings.language}>
						{#each LANGUAGES as l (l.id)}
							<button type="button" role="radio" lang={l.id} aria-checked={language() === l.id} class:on={language() === l.id} onclick={() => setLanguage(l.id)}>{l.label}</button>
						{/each}
					</div>
				</div>
				<div class="set">
					<div>
						<div class="l">{tr.settings.startAtSignIn}</div>
						<div class="d">
							{system?.autostart.supported
								? tr.settings.addsAnEntryToThe
								: tr.settings.onlyAvailableOnWindowsAnd}
						</div>
					</div>
					{#if system}
						<Switch
							checked={system.autostart.enabled}
							label={tr.settings.startAtSignIn}
							disabled={!system.autostart.supported}
							onchange={setAutostart}
						/>
					{/if}
				</div>
			</div>
		</section>

		<section class="blk">
			<h2>{tr.settings.optionalReportBranding}</h2>
			<p class="s">{tr.settings.usedForNewMacComparisons}</p>
			<ReportBrand defaults />
		</section>

		<section class="blk">
			<h2>{tr.common.desk}</h2>
			<DeskSettings />
		</section>

		<section class="blk">
			<h2>{tr.settings.aiAgents}</h2>
			{#if system}<AgentAccess enabled={system.agent.enabled} write={system.agent.write} url={system.agent.url} />{/if}
		</section>

		<section class="blk" id="backups">
			<h2>{tr.settings.backups}</h2>
			<div class="rows">
				<div class="set">
					<div>
						<div class="l">{tr.common.lastBackup}</div>
						<div class="d">
							{#if last}<span class="okc">{last.checked ? tr.settings.successfulAndChecked : tr.settings.successful}</span>, {dayTime(last.created_at)}.{:else}{tr.settings.noBackupYet}{/if}
							{tr.settings.theLastDailyAndOther(system?.backup.keep ?? 14, system?.backup.keep ?? 14)}
						</div>
					</div>
					<button type="button" class="btn out" disabled={backupBusy} onclick={backupNow}>{tr.settings.backUpNow}</button>
					{#if failed}
						<div class="err"><Icon name="alert" /><span>{tr.settings.failed(dayTime(failed.at), KIND[failed.kind] ?? failed.kind, serverText(failed.message))}</span></div>
					{/if}
				</div>
				<div class="set">
					<div>
						<div class="l">{tr.settings.secondBackupLocation}</div>
						<div class="d">
							{tr.settings.forExampleAnExternalDrive}
							{#if system?.backup.second_location}{second?.copied_at ? tr.settings.lastCopied(dayTime(second.copied_at)) : tr.settings.noCopyAtThisLocation}{/if}
						</div>
					</div>
					<form class="loc" onsubmit={(e) => { e.preventDefault(); void saveLocation(); }}>
						<input class="input" class:bad={!!locationError} bind:value={location} placeholder={tr.settings.secondFolderExample} aria-label={tr.settings.secondBackupLocation} />
						<button type="submit" class="btn out">{tr.common.apply}</button>
					</form>
					{#if locationError}
						<div class="err" role="alert"><Icon name="alert" />{locationError}</div>
					{:else if second?.message}
						<div class="err"><Icon name="alert" /><span>{tr.settings.copyFailed(dayTime(second.failed_at), serverText(second.message))}</span></div>
					{/if}
				</div>
				{#each backups as b (b.name)}
					<div class="bk">
						<span>{dayTime(b.created_at)}</span>
						<span class="q">{KIND[b.kind] ?? b.kind}</span>
						<span class="tr q">{size(b.size)}</span>
						<span class="tr">
							{#if b.damaged}
								<span class="down" title={tr.settings.theDatabaseWasAlreadyDamaged}>{tr.settings.databaseDamaged}</span>
							{:else if b.incomplete}
								<span class="down" title={tr.settings.localPhotosWereAlreadyMissing}>{tr.settings.incompletePhotosMissing}</span>
							{:else}
								<button type="button" class="btn" onclick={() => { restoring = b; restoreError = ''; restoreOpen = true; }}>{tr.settings.restore}</button>
							{/if}
						</span>
					</div>
				{/each}
			</div>
			<p class="hint note">
				{tr.settings.whatYouEnterInThe}
			</p>
		</section>

		<section class="blk">
			<h2>{tr.settings.info}</h2>
			<div class="rows">
				<div class="set"><div class="l">{tr.common.version2}</div><span class="val">{system?.version ?? ''}</span></div>
				<div class="set">
					<div class="l">{tr.settings.dataFolder}</div>
					<span class="val">
						{system?.data_dir_display ?? ''}
						<button type="button" class="btn sq" title={tr.settings.copyPath} aria-label={tr.settings.copyPath} onclick={() => system && copy(system.data_dir)}><Icon name="copy" /></button>
						{#if system?.autostart.supported}
							<button type="button" class="btn sq" title={tr.settings.openInTheFileManager} aria-label={tr.settings.openInTheFileManager} onclick={() => api.post('/api/system/open-data-dir')}><Icon name="folder" /></button>
						{/if}
					</span>
				</div>
				<div class="set">
					<div class="l">{tr.settings.logFile}</div>
					<span class="val path">{system?.log_file ?? ''}</span>
				</div>
			</div>
		</section>
	</div>
</div>

<Dialog bind:open={restoreOpen} title={tr.settings.restoreBackup}>
	{tr.settings.allSessionsAndSettingsAre(dayTime(restoring?.created_at))}
	{#if restoreError}<p class="down">{restoreError}</p>{/if}
	{#snippet actions()}
		<button type="button" class="btn out" onclick={() => (restoreOpen = false)}>{tr.common.cancel}</button>
		<button type="button" class="btn pri" onclick={restore}>{tr.common.restore}</button>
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
