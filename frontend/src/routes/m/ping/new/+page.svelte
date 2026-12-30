<script lang="ts">
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { goto } from '$app/navigation';
	import { onMount } from 'svelte';
	import { api, ApiError } from '#lib/api.ts';
	import Icon from '#lib/components/Icon.svelte';
	import ImportPanel from '#lib/components/ImportPanel.svelte';
	import PageHeader from '#lib/components/PageHeader.svelte';
	import Switch from '#lib/components/Switch.svelte';
	import { requestNotificationPermission } from '#lib/notify.ts';
	import { loadSummary, ping } from '#lib/ping.svelte.ts';
	import { setTitle } from '#lib/title.svelte.ts';
	import type { ParsePreview } from '#lib/types.ts';

	let name = $state('');
	let customer = $state('');
	let interval = $state(1);
	let sound = $state(false);
	let notify = $state(false);
	let format = $state<'paste' | 'csv' | 'sshawk'>('paste');
	let content = $state('');
	let preview = $state<ParsePreview | null>(null);
	let error = $state('');
	let busy = $state(false);

	onMount(() => setTitle(() => tr.ping.newSessionNetdeck));

	const skipped = $derived((preview?.invalid ?? 0) + (preview?.duplicates ?? 0));
	const ready = $derived(preview?.ready ?? 0);
	const max = $derived(ping.summary?.max_targets_per_session ?? 1024);
	const intervalOk = $derived(Number.isInteger(interval) && interval >= 1 && interval <= 60);
	const canCreate = $derived(name.trim() !== '' && ready > 0 && ready <= max && intervalOk && !busy);
	const label = $derived(
		tr.ping.createSessionWith(ready, ready === 1 ? tr.common.target : tr.ping.targetsLower) +
			(skipped ? tr.ping.skip(skipped, skipped === 1 ? tr.ping.oneLine : tr.ping.lines) : '')
	);

	async function create() {
		busy = true;
		error = '';
		try {
			const { id } = await api.post<{ id: number }>('/api/m/ping/sessions', {
				name,
				customer,
				interval_s: interval,
				sound,
				notify,
				format,
				content,
				accept_skips: skipped > 0
			});
			await loadSummary();
			await goto(`/m/ping/${id}`);
		} catch (e) {
			error = e instanceof ApiError ? e.message : tr.ping.theSessionCouldNotBe;
		} finally {
			busy = false;
		}
	}
</script>

<PageHeader>
	{#snippet crumbs()}
		<a href="/m/ping">{tr.ping.pingMonitor}</a><Icon name="chevron-right" /><b>{tr.ping.newSession}</b>
	{/snippet}
</PageHeader>

<div class="ns">
	<div class="form">
		<input class="title-in" bind:value={name} placeholder={tr.ping.nameOfTheSession} aria-label={tr.ping.nameOfTheSession} maxlength="120" />
		<input class="note-in" bind:value={customer} placeholder={tr.ping.customerSite} aria-label={tr.ping.customerAndSite} maxlength="120" />
		<div class="fl">
			<label for="interval">{tr.ping.interval}</label>
			<div class="input with-unit" class:bad={!intervalOk}>
				<input id="interval" type="number" min="1" max="60" step="1" bind:value={interval} />
				<span>{tr.ping.seconds}</span><span class="hint">{tr.ping.n1To60S}</span>
			</div>
			<span class="hint">{tr.ping.aTargetCountsAsUnreachable}</span>
		</div>
		<div class="tg2"><span>{tr.ping.soundWhenADeviceIs}</span><Switch bind:checked={sound} label={tr.ping.sound} /></div>
		<div class="tg2">
			<span>{tr.ping.systemNotification}</span>
			<Switch
				bind:checked={notify}
				label={tr.ping.systemNotification}
				onchange={async (on) => {
					if (on) notify = await requestNotificationPermission();
				}}
			/>
		</div>
		<div class="hint bottom-note">
			{tr.ping.measuringStartsAtOnceCapture}
		</div>
	</div>
	<ImportPanel {max} bind:format bind:content bind:preview />
</div>
<div class="bottom">
	<span class="hint" class:down={!!error}>
		{error || tr.ping.netdeckOnlySkipsInvalidAnd}
	</span>
	<a class="btn out" href="/m/ping">{tr.common.cancel}</a>
	<button type="button" class="btn pri" disabled={!canCreate} onclick={create}>{label}</button>
</div>

<style>
	.ns {
		flex: 1;
		display: grid;
		grid-template-columns: 300px 1fr;
		min-height: 0;
	}
	.form {
		padding: 28px 20px;
		border-right: 1px solid var(--line);
		display: flex;
		flex-direction: column;
		gap: 20px;
	}
	.title-in {
		font-size: 15px;
		font-weight: 600;
		letter-spacing: -0.01em;
		padding: 0 0 10px;
		border: 0;
		border-bottom: 1px solid var(--line);
		background: none;
		outline: none;
	}
	.title-in:focus {
		border-bottom-color: var(--accent);
	}
	.note-in {
		color: var(--soft);
		margin-top: -8px;
		border: 0;
		background: none;
		outline: none;
		padding: 0;
	}
	.fl {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	.fl label {
		color: var(--soft);
		font-weight: 500;
	}
	.with-unit {
		display: flex;
		align-items: center;
		gap: 6px;
	}
	.with-unit input {
		width: 44px;
		border: 0;
		background: none;
		outline: none;
	}
	.with-unit .hint {
		margin-left: auto;
	}
	.tg2 {
		gap: 12px;
		display: flex;
		justify-content: space-between;
		align-items: center;
	}
	.bottom-note {
		margin-top: auto;
	}
	.bottom {
		height: 56px;
		flex: none;
		border-top: 1px solid var(--line);
		display: flex;
		align-items: center;
		justify-content: flex-end;
		gap: 10px;
		padding: 0 16px 0 24px;
	}
	.bottom .hint {
		margin-right: auto;
		font-size: 12.5px;
	}
	/* Half a screen: the details above the import. */
	@media (max-width: 1180px) {
		.ns {
			display: block;
			overflow: auto;
		}
		.form {
			border-right: 0;
			border-bottom: 1px solid var(--line);
			padding: 18px 20px;
			gap: 14px;
		}
		.bottom {
			height: auto;
			flex-wrap: wrap;
			padding-block: 10px;
		}
		.bottom .hint {
			flex: 1 0 100%;
		}
	}
</style>
