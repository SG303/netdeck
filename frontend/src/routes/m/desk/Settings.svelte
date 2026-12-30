<script lang="ts">
	// "Desk" section of the settings page: editor, note types and ZIP transfer.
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
			toast(e instanceof ApiError ? e.message : 'Speichern fehlgeschlagen');
		}
	}

	function setVim(vim: boolean) {
		if (settings) void store({ ...settings, vim }, vim ? 'Vim-Modus eingeschaltet' : 'Vim-Modus ausgeschaltet');
	}

	function addType(event: SubmitEvent) {
		event.preventDefault();
		const name = draft.trim();
		if (!settings || !name) return;
		draft = '';
		void store({ ...settings, types: [...settings.types, name] }, `Typ ${name} hinzugefügt`);
	}
</script>

{#if settings}
	<div class="rows">
		<div class="set">
			<div>
				<div class="l">Vim-Modus im Editor</div>
				<div class="d">Gilt für alle Desk-Editoren. Mit jj oder Esc in den Normalmodus.</div>
			</div>
			<Switch
				checked={settings.vim}
				label="Vim-Modus im Editor"
				onchange={setVim}
			/>
		</div>
		<div class="set types">
			<div>
				<div class="l">Typen</div>
				<div class="d">Auswahl im Feld «Typ». Bestehende Notizen behalten ihren Typ.</div>
			</div>
			<div class="chips">
				{#each settings.types as name (name)}
					<span class="chip">
						{name}
						<button
							type="button"
							aria-label="Typ {name} entfernen"
							onclick={() =>
								settings &&
								void store(
									{ ...settings, types: settings.types.filter((t) => t !== name) },
									`Typ ${name} entfernt`
								)}><Icon name="x" /></button
						>
					</span>
				{/each}
				<form onsubmit={addType}>
					<input class="input" bind:value={draft} placeholder="Neuer Typ" aria-label="Neuer Typ" maxlength="60" />
				</form>
			</div>
		</div>
		<div class="set">
			<div>
				<div class="l">Import und Export</div>
				<div class="d">Notizen, Tasks und Bilder als Markdown-ZIP übertragen.</div>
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
