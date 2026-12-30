<script lang="ts">
	import { asked, reply } from '../ask.svelte';
	import Dialog from './Dialog.svelte';
</script>

<Dialog bind:open={() => asked.question !== null, (open) => open || reply(false)} title={asked.question?.title ?? ''}>
	{asked.question?.text ?? ''}
	{#snippet actions()}
		<button type="button" class="btn out" onclick={() => reply(false)}>Abbrechen</button>
		<button
			type="button"
			class="btn"
			class:pri={!asked.question?.danger}
			class:danger={asked.question?.danger}
			onclick={() => reply(true)}>{asked.question?.action}</button
		>
	{/snippet}
</Dialog>
