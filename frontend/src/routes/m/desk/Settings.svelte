<script lang="ts">
	// "Desk" section of the settings page: editor, note types and ZIP transfer.
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { onMount } from 'svelte';
	import { api, ApiError } from '#lib/api.ts';
	import Icon from '#lib/components/Icon.svelte';
	import Switch from '#lib/components/Switch.svelte';
	import { toast } from '#lib/toast.svelte.ts';
	import Transfer from './Transfer.svelte';
	import type { DeskSettings } from './model';

	let settings = $state<DeskSettings | null>(null);
	let draft = $state('');

	onMount(() => {
		void api.get<DeskSettings>('/api/m/desk/settings').then((s) => (settings = s));
	});

	async function store(next: DeskSettings, done: string) {
		try {
			settings = await api.put<DeskSettings>('/api/m/desk/settings', next);
			toast(done);
		} catch (e) {
			toast(e instanceof ApiError ? e.message : tr.common.savingFailed2);
		}
	}

	function setVim(vim: boolean) {
		if (settings) void store({ ...settings, vim }, vim ? tr.desk.vimModeOn : tr.desk.vimModeOff);
	}

	function addType(event: SubmitEvent) {
		event.preventDefault();
		const name = draft.trim();
		if (!settings || !name) return;
		draft = '';
		void store({ ...settings, types: [...settings.types, name] }, tr.desk.typeAdded(name));
	}
</script>

{#if settings}
	<div class="rows">
		<div class="set">
			<div>
				<div class="l">{tr.desk.vimModeInTheEditor}</div>
				<div class="d">{tr.desk.forAllDeskEditorsPress}</div>
			</div>
			<Switch
				checked={settings.vim}
				label={tr.desk.vimModeInTheEditor}
				onchange={setVim}
			/>
		</div>
		<div class="set types">
			<div>
				<div class="l">{tr.desk.types}</div>
				<div class="d">{tr.desk.choicesInTheTypeField}</div>
			</div>
			<div class="chips">
				{#each settings.types as name (name)}
					<span class="chip">
						{name}
						<button
							type="button"
							aria-label={tr.desk.removeType(name)}
							onclick={() =>
								settings &&
								void store(
									{ ...settings, types: settings.types.filter((t) => t !== name) },
									tr.desk.typeRemoved(name)
								)}><Icon name="x" /></button
						>
					</span>
				{/each}
				<form onsubmit={addType}>
					<input class="input" bind:value={draft} placeholder={tr.desk.newType} aria-label={tr.desk.newType} maxlength="60" />
				</form>
			</div>
		</div>
		<div class="set">
			<div>
				<div class="l">{tr.desk.importAndExport}</div>
				<div class="d">{tr.desk.moveNotesTasksAndImages}</div>
			</div>
			<div class="chips"><Transfer /></div>
		</div>
	</div>
{/if}

<style>
	/* Same rows as the rest of the settings page. */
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
	.types {
		align-items: flex-start;
	}
	.chips {
		display: flex;
		flex-wrap: wrap;
		justify-content: flex-end;
		gap: 6px;
		max-width: 340px;
	}
	.chip {
		display: inline-flex;
		align-items: center;
		gap: 2px;
		height: 28px;
		padding: 0 4px 0 10px;
		border: 1px solid var(--line-strong);
		border-radius: 6px;
		font-weight: 500;
	}
	.chip button {
		display: inline-flex;
		padding: 4px;
		border-radius: 4px;
		color: var(--soft);
	}
	.chip button:hover {
		color: var(--ink);
		background: var(--hover);
	}
	.chip :global(.i) {
		width: 13px;
		height: 13px;
	}
	.chips .input {
		width: 120px;
	}
</style>
