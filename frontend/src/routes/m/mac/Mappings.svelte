<script lang="ts">
	import { tr } from '#lib/i18n/index.svelte.ts';
	let { vlans = $bindable(), ports = $bindable() }: {
		vlans: Record<string,string>; ports: Record<string,string>;
	} = $props();
	let vlan = $state('');
	let target = $state('');
	let from = $state('');
	let to = $state('');
	function valid(value: string) {
		return /^[1-9]\d{0,3}$/.test(value) && Number(value) <= 4094;
	}
</script>

<div class="pair">
	<section>
		<h2>{tr.mac.vlanMapping}</h2>
		<p class="hint">{tr.mac.withoutAnEntryTheSame}</p>
		<div class="toolbar">
			<input class="input" placeholder={tr.mac.oldVlan} aria-label={tr.mac.oldVlan} bind:value={vlan} />
			→ <input class="input" placeholder={tr.mac.newVlan} aria-label={tr.mac.newVlan} bind:value={target} />
			<button class="btn out" disabled={!valid(vlan) || !valid(target)} onclick={() => {
				vlans = { ...vlans, [vlan]: target }; vlan = ''; target = '';
			}}>{tr.mac.mapVlan}</button>
		</div>
		{#each Object.entries(vlans) as [a,b] (a)}
			<p>{tr.mac.vlan(a, b)} <button class="btn" onclick={() => {
				const next = { ...vlans }; delete next[a]; vlans = next;
			}}>{tr.common.remove}</button></p>
		{/each}
	</section>
	<section>
		<h2>{tr.mac.expectedPortChanges}</h2>
		<p class="hint">{tr.mac.enterSwitchPortExactlyWithout}</p>
		<div class="toolbar">
			<input class="input" aria-label={tr.mac.oldPort} placeholder="{tr.mac.before}/Gi1" bind:value={from} maxlength="120" />
			→ <input class="input" aria-label={tr.mac.newPort} placeholder="{tr.mac.after}/GE1" bind:value={to} maxlength="120" />
			<button class="btn out" disabled={!from.includes('/') || !to.includes('/')} onclick={() => {
				ports = { ...ports, [from.trim()]: to.trim() }; from = ''; to = '';
			}}>{tr.mac.mapPort}</button>
		</div>
		{#each Object.entries(ports) as [a,b] (a)}
			<p>{a} → {b} <button class="btn" onclick={() => {
				const next = { ...ports }; delete next[a]; ports = next;
			}}>{tr.common.remove}</button></p>
		{/each}
	</section>
</div>
<style>
	input { width: 105px; flex: 1; }
</style>
