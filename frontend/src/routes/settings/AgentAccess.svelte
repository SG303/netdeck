<script lang="ts">
	// "KI-Agenten" section of the settings page: the switch and the key for /mcp.
	import { untrack } from 'svelte';
	import { api, ApiError } from '#lib/api.ts';
	import Dialog from '#lib/components/Dialog.svelte';
	import Icon from '#lib/components/Icon.svelte';
	import Switch from '#lib/components/Switch.svelte';
	import { toast } from '#lib/toast.svelte.ts';

	let { enabled, write, url }: { enabled: boolean; write: boolean; url: string } = $props();

	let on = $state(untrack(() => enabled));
	let writing = $state(untrack(() => write));
	// The server returns a new key once and keeps only its hash.
	let key = $state<string | null>(null);
	let replaceOpen = $state(false);

	async function set(next: boolean, done: string) {
		try {
			const result = await api.put<{ enabled: boolean; write: boolean; key: string | null }>('/api/system/agent', { enabled: next });
			on = result.enabled;
			writing = result.write;
			key = result.key;
			toast(done);
		} catch (e) {
			toast(e instanceof ApiError ? e.message : 'Speichern fehlgeschlagen');
		}
	}

	async function allow(next: boolean) {
		try {
			writing = (await api.put<{ write: boolean }>('/api/system/agent/write', { write: next })).write;
			toast(writing ? 'Agenten dürfen schreiben' : 'Agenten dürfen nur noch lesen');
		} catch (e) {
			toast(e instanceof ApiError ? e.message : 'Speichern fehlgeschlagen');
		}
	}

	async function replaceKey() {
		replaceOpen = false;
		await set(true, 'Neuer Schlüssel erstellt');
	}

	async function copy(text: string, done: string) {
		try {
			await navigator.clipboard.writeText(text);
			toast(done);
		} catch {
			toast('Kopieren nicht möglich');
		}
	}
</script>

<div class="rows">
	<div class="set">
		<div>
			<div class="l">Zugriff für KI-Agenten</div>
			<div class="d">
				Agenten auf diesem Gerät lesen alle Module. Was ein Agent liest, geht an den Anbieter seines KI-Modells.
			</div>
		</div>
		<Switch
			bind:checked={() => on, (next) => void set(next, next ? 'Zugriff eingeschaltet' : 'Zugriff ausgeschaltet, Schlüssel gelöscht')}
			label="Zugriff für KI-Agenten"
		/>
	</div>
	{#if on}
		<div class="set">
			<div>
				<div class="l">Darf schreiben</div>
				<div class="d">
					In Desk, Ping-Monitor, MAC-Abgleich und Skizzen anlegen und ändern. Löschen können Agenten darüber
					nichts. Nach dem Umschalten im Agenten ein neues Gespräch beginnen.
				</div>
			</div>
			<Switch bind:checked={() => writing, (next) => void allow(next)} label="Darf schreiben" />
		</div>
		<div class="set">
			<div>
				<div class="l">Adresse</div>
				<div class="d">Im Agenten als MCP-Server vom Typ HTTP eintragen.</div>
			</div>
			<span class="val">
				<code>{url}</code>
				<button type="button" class="btn sq" title="Adresse kopieren" aria-label="Adresse kopieren" onclick={() => copy(url, 'Adresse kopiert')}><Icon name="copy" /></button>
			</span>
		</div>
		<div class="set">
			<div>
				<div class="l">Schlüssel</div>
				<div class="d">
					{#if key}
						Jetzt kopieren, er wird nur einmal angezeigt. Im Agenten als geheimen Header «Authorization» eintragen.
					{:else}
						Eingerichtet. Geht er verloren, erstelle einen neuen.
					{/if}
				</div>
			</div>
			{#if !key}
				<button type="button" class="btn out" onclick={() => (replaceOpen = true)}>Neuer Schlüssel…</button>
			{:else}
				<span class="val key">
					<code>Bearer {key}</code>
					<button type="button" class="btn out" onclick={() => copy(`Bearer ${key}`, 'Schlüssel kopiert')}>Kopieren</button>
				</span>
			{/if}
		</div>
	{/if}
</div>

<Dialog bind:open={replaceOpen} title="Neuen Schlüssel erstellen?">
	Der bisherige Schlüssel gilt danach nicht mehr. Trage den neuen in jedem Agenten ein, der netdeck verwendet.
	Er darf zuerst nur lesen.
	{#snippet actions()}
		<button type="button" class="btn out" onclick={() => (replaceOpen = false)}>Abbrechen</button>
		<button type="button" class="btn pri" onclick={replaceKey}>Schlüssel erstellen</button>
	{/snippet}
</Dialog>

<style>
	/* Same rows as the rest of the settings page. */
	.set {
		display: grid;
		grid-template-columns: minmax(0, 1fr) auto;
		gap: 10px 16px;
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
		max-width: 66ch;
	}
	.val {
		display: flex;
		align-items: center;
		gap: 6px;
		color: var(--soft);
	}
	.key {
		grid-column: 1 / -1;
		justify-content: space-between;
		gap: 12px;
		color: var(--ink);
	}
	code {
		font-size: 12px;
		overflow-wrap: anywhere;
		user-select: all;
	}
</style>
