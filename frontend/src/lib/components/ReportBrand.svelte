<script lang="ts">
	import { onMount } from 'svelte';
	import { api } from '../api';
	import { toast } from '../toast.svelte';
	import type { Brand } from '../brand';

	function errorText(e: unknown) { return e instanceof Error ? e.message : 'Berichtsvorlage prüfen.'; }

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
			toast('Berichtsvorlage gespeichert');
		} catch (e) { error = errorText(e); }
	}
	function upload(file?: File) {
		if (!file) return;
		error = '';
		if (!['image/png','image/jpeg'].includes(file.type) || file.size > 1_000_000) {
			error = 'PNG oder JPEG bis 1 MB auswählen.';
			return;
		}
		const reader = new FileReader();
		reader.onload = () => {
			const image = new Image();
			image.onload = () => {
				if (image.width > 2400 || image.height > 2400) error = 'Maximal 2400 × 2400 Pixel.';
				else brand.logo = image.src;
			};
			image.onerror = () => error = 'Ungültiges Logo.';
			if (typeof reader.result === 'string') image.src = reader.result;
		};
		reader.readAsDataURL(file);
	}
</script>

<div class="brand">
	<label>Firma<input class="input" bind:value={brand.company} maxlength="500" /></label>
	<label>Techniker<input class="input" bind:value={brand.technician} maxlength="500" /></label>
	<label>Fusszeile<input class="input" bind:value={brand.footer} maxlength="500" /></label>
	<label>Logo (PNG, JPEG)<input type="file" accept="image/png,image/jpeg" onchange={e => upload(e.currentTarget.files?.[0])} /></label>
	{#if brand.logo}
		<img src={brand.logo} alt="Firmenlogo" />
		<button class="btn out" onclick={() => brand.logo = ''}>Logo entfernen</button>
	{/if}
</div>
{#if error}<p class="down">{error}</p>{/if}
{#if defaults}<button class="btn out" onclick={save}>Berichtsvorlage speichern</button>{/if}

<style>
	.brand { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(210px,100%),1fr)); gap: 12px; margin: 12px 0; }
	label { display: grid; min-width: 0; gap: 4px; color: var(--soft); }
	input { max-width: 100%; }
	img { max-width: 140px; max-height: 60px; }
</style>
