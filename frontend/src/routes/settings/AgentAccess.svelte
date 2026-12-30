<script lang="ts">
	// "KI-Agenten" section of the settings page: the switch and the key for /mcp.
	import { tr } from '#lib/i18n/index.svelte.ts';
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
			toast(e instanceof ApiError ? e.message : tr.common.savingFailed2);
		}
	}

	async function allow(next: boolean) {
		try {
			writing = (await api.put<{ write: boolean }>('/api/system/agent/write', { write: next })).write;
			toast(writing ? tr.settings.agentsMayWrite : tr.settings.agentsMayOnlyReadNow);
		} catch (e) {
			toast(e instanceof ApiError ? e.message : tr.common.savingFailed2);
		}
	}

	async function replaceKey() {
		replaceOpen = false;
		await set(true, tr.settings.newKeyCreated);
	}

	async function copy(text: string, done: string) {
		try {
			await navigator.clipboard.writeText(text);
			toast(done);
		} catch {
			toast(tr.common.copyingIsNotPossible);
		}
	}
</script>

<div class="rows">
	<div class="set">
		<div>
			<div class="l">{tr.settings.accessForAiAgents}</div>
			<div class="d">
				{tr.settings.agentsOnThisDeviceRead}
			</div>
		</div>
		<Switch
			bind:checked={() => on, (next) => void set(next, next ? tr.settings.accessSwitchedOn : tr.settings.accessSwitchedOffKeyDeleted)}
			label={tr.settings.accessForAiAgents}
		/>
	</div>
	{#if on}
		<div class="set">
			<div>
				<div class="l">{tr.settings.mayWrite}</div>
				<div class="d">
					{tr.settings.createAndChangeEntriesIn}
				</div>
			</div>
			<Switch bind:checked={() => writing, (next) => void allow(next)} label={tr.settings.mayWrite} />
		</div>
		<div class="set">
			<div>
				<div class="l">{tr.common.address}</div>
				<div class="d">{tr.settings.enterInTheAgentAs}</div>
			</div>
			<span class="val">
				<code>{url}</code>
				<button type="button" class="btn sq" title={tr.settings.copyAddress} aria-label={tr.settings.copyAddress} onclick={() => copy(url, tr.settings.addressCopied)}><Icon name="copy" /></button>
			</span>
		</div>
		<div class="set">
			<div>
				<div class="l">{tr.settings.key}</div>
				<div class="d">
					{#if key}
						{tr.settings.copyItNowItIs}
					{:else}
						{tr.settings.setUpIfYouLose}
					{/if}
				</div>
			</div>
			{#if !key}
				<button type="button" class="btn out" onclick={() => (replaceOpen = true)}>{tr.settings.newKey}</button>
			{:else}
				<span class="val key">
					<code>Bearer {key}</code>
					<button type="button" class="btn out" onclick={() => copy(`Bearer ${key}`, tr.settings.keyCopied)}>{tr.common.copy}</button>
				</span>
			{/if}
		</div>
	{/if}
</div>

<Dialog bind:open={replaceOpen} title={tr.settings.createANewKey}>
	{tr.settings.theCurrentKeyStopsWorking}
	{#snippet actions()}
		<button type="button" class="btn out" onclick={() => (replaceOpen = false)}>{tr.common.cancel}</button>
		<button type="button" class="btn pri" onclick={replaceKey}>{tr.settings.createKey}</button>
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
