<script lang="ts">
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
		<h2>VLAN-Zuordnung</h2>
		<p class="hint">Ohne Vorgabe gilt dieselbe VLAN-ID.</p>
		<div class="toolbar">
			<input class="input" placeholder="VLAN alt" aria-label="VLAN alt" bind:value={vlan} />
			→ <input class="input" placeholder="VLAN neu" aria-label="VLAN neu" bind:value={target} />
			<button class="btn out" disabled={!valid(vlan) || !valid(target)} onclick={() => {
				vlans = { ...vlans, [vlan]: target }; vlan = ''; target = '';
			}}>VLAN zuordnen</button>
		</div>
		{#each Object.entries(vlans) as [a,b] (a)}
			<p>VLAN {a} → {b} <button class="btn" onclick={() => {
				const next = { ...vlans }; delete next[a]; vlans = next;
			}}>Entfernen</button></p>
		{/each}
	</section>
	<section>
		<h2>Erwartete Portwechsel</h2>
		<p class="hint">Switch/Port exakt angeben. Ohne Zuordnung sind Portwechsel informativ.</p>
		<div class="toolbar">
			<input class="input" aria-label="Port alt" placeholder="Vorher/Gi1" bind:value={from} maxlength="120" />
			→ <input class="input" aria-label="Port neu" placeholder="Nachher/GE1" bind:value={to} maxlength="120" />
			<button class="btn out" disabled={!from.includes('/') || !to.includes('/')} onclick={() => {
				ports = { ...ports, [from.trim()]: to.trim() }; from = ''; to = '';
			}}>Port zuordnen</button>
		</div>
		{#each Object.entries(ports) as [a,b] (a)}
			<p>{a} → {b} <button class="btn" onclick={() => {
				const next = { ...ports }; delete next[a]; ports = next;
			}}>Entfernen</button></p>
		{/each}
	</section>
</div>
<style>
	input { width: 105px; flex: 1; }
</style>
