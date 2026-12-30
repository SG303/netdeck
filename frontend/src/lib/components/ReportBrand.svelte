<script lang="ts">
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { onMount } from 'svelte';
	import { api } from '../api';
	import { toast } from '../toast.svelte';
	import type { Brand } from '../brand';

	function errorText(e: unknown) { return e instanceof Error ? e.message : tr.settings.checkTheReportBranding; }

	let { brand = $bindable({company:'', technician:'', footer:'', logo:''}), defaults = false }: {
		brand?: Brand; defaults?: boolean;
	} = $props();
	let error = $state('');
	onMount(() => {
		if (defaults) void api.get<Brand>('/api/brand').then(value => brand = value)
			.catch((e: unknown) => error = errorText(e));
	});

	async function save() {
		try {
			await api.put('/api/brand', brand);
			error = '';
			toast(tr.settings.reportBrandingSaved);
		} catch (e) { error = errorText(e); }
	}
	function upload(file?: File) {
		if (!file) return;
		error = '';
		if (!['image/png','image/jpeg'].includes(file.type) || file.size > 1_000_000) {
			error = tr.settings.chooseAPngOrJpeg;
			return;
		}
		const reader = new FileReader();
		reader.onload = () => {
			const image = new Image();
			image.onload = () => {
				if (image.width > 2400 || image.height > 2400) error = tr.settings.atMost24002400Pixels;
				else brand.logo = image.src;
			};
			image.onerror = () => error = tr.settings.invalidLogo;
			if (typeof reader.result === 'string') image.src = reader.result;
		};
		reader.readAsDataURL(file);
	}
</script>

<div class="brand">
	<label>{tr.settings.company}<input class="input" bind:value={brand.company} maxlength="500" /></label>
	<label>{tr.settings.engineer}<input class="input" bind:value={brand.technician} maxlength="500" /></label>
	<label>{tr.settings.footer}<input class="input" bind:value={brand.footer} maxlength="500" /></label>
	<label>{tr.settings.logoPngJpeg}<input type="file" accept="image/png,image/jpeg" onchange={e => upload(e.currentTarget.files?.[0])} /></label>
	{#if brand.logo}
		<img src={brand.logo} alt={tr.settings.companyLogo} />
		<button class="btn out" onclick={() => brand.logo = ''}>{tr.settings.removeLogo}</button>
	{/if}
</div>
{#if error}<p class="down">{error}</p>{/if}
{#if defaults}<button class="btn out" onclick={save}>{tr.settings.saveReportBranding}</button>{/if}

<style>
	.brand { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(210px,100%),1fr)); gap: 12px; margin: 12px 0; }
	label { display: grid; min-width: 0; gap: 4px; color: var(--soft); }
	input { max-width: 100%; }
	img { max-width: 140px; max-height: 60px; }
</style>
