<script lang="ts">
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { setTitle } from '#lib/title.svelte.ts';
	import DeskHeader from '../DeskHeader.svelte';
	import TaskView from '../TaskView.svelte';

	setTitle(() => tr.desk.tasksDesk);
</script>

<DeskHeader details>
	{#snippet tools()}{/snippet}
</DeskHeader>
<TaskView />
