<script lang="ts">
	// Earlier states of a sketch; restoring one keeps the current state in this list.
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { onMount } from 'svelte';
	import { api, ApiError } from '#lib/api.ts';
	import Icon from '#lib/components/Icon.svelte';
	import SketchThumb from '#lib/components/SketchThumb.svelte';
	import { dayTime } from '#lib/format.ts';
	import { versionPreview, type Version } from './model';

	let {
		id,
		revision,
		disabled,
		onrestore,
		onclose
	}: {
		id: string | null;
		revision: number;
		disabled: boolean;
		onrestore: (version: number) => void;
		onclose: () => void;
	} = $props();

	const REASON = $derived({ edit: '', restore: tr.sketch.beforeRestoring, agent: tr.sketch.beforeAChangeByAn });

	let versions = $state.raw<Version[]>([]);
	let error = $state('');
	let loaded = $state(false);
	let close = $state<HTMLButtonElement>();

	$effect(() => {
		// Every save can add a version.
		void revision;
		if (!id) {
			loaded = true;
			return;
		}
		let stale = false;
		api.get<Version[]>(`/api/m/sketch/entries/${id}/versions`).then(
			(found) => {
				if (stale) return;
				versions = found;
				error = '';
				loaded = true;
			},
			(e: unknown) => {
				if (!stale) error = e instanceof ApiError ? e.message : tr.common.loadingFailed;
			}
		);
		return () => (stale = true);
	});

	onMount(() => close?.focus());
</script>

<aside aria-label={tr.sketch.earlierVersions}>
	<header>
		<h2>{tr.sketch.earlierVersions}</h2>
		<button bind:this={close} type="button" class="btn sq" aria-label={tr.common.close2} onclick={onclose}><Icon name="x" /></button>
	</header>
	{#if error}
		<p class="hint down" role="alert">{error}</p>
	{:else if loaded && !versions.length}
		<p class="hint">
			{tr.sketch.noneYetNetdeckKeepsA}
		</p>
	{/if}
	<ol>
		{#each versions as version (version.id)}
			<li>
				<SketchThumb src={versionPreview(version)} images={version.images} />
				<div class="line">
					<span class="when">{dayTime(version.saved)}</span>
					<button type="button" class="btn out" {disabled} onclick={() => onrestore(version.id)}>{tr.common.restore}</button>
				</div>
				{#if REASON[version.reason]}<span class="hint">{REASON[version.reason]}</span>{/if}
			</li>
		{/each}
	</ol>
</aside>

<style>
	aside {
		flex: none;
		width: 264px;
		padding: 10px 16px 24px;
		overflow: auto;
		border-left: 1px solid var(--line);
		background: var(--surface);
	}
	header {
		display: flex;
		align-items: center;
		justify-content: space-between;
		margin-bottom: 10px;
	}
	h2 {
		margin: 0;
	}
	ol {
		list-style: none;
		padding: 0;
		display: flex;
		flex-direction: column;
		gap: 20px;
	}
	.line {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 8px;
		margin-top: 8px;
	}
	.when {
		font-variant-numeric: tabular-nums;
	}
</style>
