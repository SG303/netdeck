<script lang="ts">
	let { tables, logo }: { tables: Record<string,string[][]>; logo: string } = $props();
</script>

<article class="mac-print">
	{#if logo}<img src={logo} alt="Firmenlogo" />{/if}
	<h1>MAC-Abgleich</h1>
	{#each Object.entries(tables) as [name, table] (name)}
		<h2>{name}</h2>
		<table>
			<thead><tr>{#each table[0] as heading (heading)}<th>{heading}</th>{/each}</tr></thead>
			<tbody>
				{#each table.slice(1) as row, i (i)}
					<tr>{#each row as value, j (j)}<td>{value}</td>{/each}</tr>
				{:else}
					<tr><td colspan={table[0].length}>Keine Einträge</td></tr>
				{/each}
			</tbody>
		</table>
	{/each}
</article>

<style>
	.mac-print { display: none; }
	@media print {
		@page { size: A4 landscape; margin: 13mm; }
		:global(html:has(.mac-print)), :global(body:has(.mac-print)), :global(.canvas:has(.mac-print)),
		:global(.inset:has(.mac-print)), :global(.page:has(.mac-print)) {
			display: block !important; background: white !important; color: #17253b; height: auto; overflow: visible;
			margin: 0; padding: 0; border: 0; color-scheme: light;
		}
		:global(body:has(.mac-print) *:not(:has(.mac-print),.mac-print,.mac-print *)) { display: none !important; }
		.mac-print { display: block; font: 9pt/1.45 Arial, sans-serif; }
		/* Sizes of its own: the report does not follow the look of the app. */
		h1 { font-size: 22px; line-height: inherit; letter-spacing: -.01em; border-bottom: 2pt solid #375888; padding: 3mm 0; }
		img { float: right; max-height: 12mm; max-width: 45mm; }
		h2 { font-size: 13px; line-height: inherit; letter-spacing: normal; color: #243958; margin: 6mm 0 2mm; font-weight: bold; break-after: avoid; }
		table { table-layout: fixed; font-size: 8pt; }
		.mac-print table :is(td,th) { color: #233247; border-bottom: 1px solid #ccd4df; padding: 1.5mm; font-size: inherit; }
		.mac-print table th { background: #edf2f7; print-color-adjust: exact; }
		tr { break-inside: avoid; }
	}
</style>
