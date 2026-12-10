<script lang="ts">
	let { big = false }: { big?: boolean } = $props();
</script>

<span class="mark" class:big aria-hidden="true">
	{#each { length: 9 }, i (i)}<i class:g={i === 1 || i === 5}></i>{/each}
</span>

<style>
	.mark {
		width: 20px;
		height: 20px;
		border-radius: 5px;
		background: var(--raised);
		border: 1px solid var(--line-strong);
		display: grid;
		grid-template-columns: repeat(3, 3px);
		gap: 2px;
		place-content: center;
		flex: none;
	}
	.mark i {
		width: 3px;
		height: 3px;
		border-radius: 0.5px;
		background: var(--t3);
	}
	.mark i.g {
		background: var(--up);
	}
	.big {
		width: 28px;
		height: 28px;
		border-radius: 7px;
		grid-template-columns: repeat(3, 4px);
		gap: 3px;
	}
	.big i {
		width: 4px;
		height: 4px;
		border-radius: 1px;
	}
</style>
