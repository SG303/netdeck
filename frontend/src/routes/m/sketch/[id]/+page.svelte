<script lang="ts">
	import { untrack } from 'svelte';
	import { page } from '$app/state';
	import Sketch from '../Sketch.svelte';

	// A new sketch gets its address with the first save; the canvas stays mounted for
	// that change and is recreated for any other sketch. Not reactive on purpose.
	const shown = { id: untrack(() => page.params.id ?? 'new') };
	let generation = $state(0);
	const created = ({ id }: { id: string }) => {
		shown.id = id;
	};
	$effect(() => {
		const id = page.params.id ?? 'new';
		untrack(() => {
			if (id === shown.id) return;
			shown.id = id;
			generation++;
		});
	});
</script>

{#key generation}
	<Sketch id={shown.id} oncreated={created} />
{/key}
