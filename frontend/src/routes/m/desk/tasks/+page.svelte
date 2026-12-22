<script lang="ts">
	import { setTitle } from '#lib/title.svelte.ts';
	import DeskHeader from '../DeskHeader.svelte';
	import TaskView from '../TaskView.svelte';

	setTitle('Tasks – Desk');
</script>

<DeskHeader details>
	{#snippet tools()}{/snippet}
</DeskHeader>
<TaskView />
