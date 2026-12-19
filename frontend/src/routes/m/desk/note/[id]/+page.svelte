<script lang="ts">
	import { untrack } from 'svelte';
	import { page } from '$app/state';
	import NoteEditor from '../../NoteEditor.svelte';

	// A new note gets its id on the first save and the address follows; the
	// editor stays mounted for that change and is recreated for any other note.
	// Not reactive on purpose: only the generation recreates the editor.
	const shown = { id: untrack(() => page.params.id ?? 'new') };
	let generation = $state(0);
	const created = (id: string) => {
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
	<NoteEditor id={shown.id} oncreated={created} />
{/key}
