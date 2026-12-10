<script lang="ts">
	let { big = false }: { big?: boolean } = $props();
</script>

<!-- Same drawing as static/icons/icon.svg -->
<svg class="mark" class:big viewBox="0 0 64 64" aria-hidden="true">
	<rect width="64" height="64" rx="14" fill="#17181b" />
	<path
		d="M21 21V15C21 12.2 23.2 10.5 26 10.5H38C40.8 10.5 43 12.2 43 15V21"
		fill="none"
		stroke="#e8e9ec"
		stroke-width="3.6"
		stroke-linejoin="round"
	/>
	<path d="M15 20H49L56 26V29H54V37H37.2L29.2 29H8V26Z" fill="#6c8cf5" />
	<path d="M10 37H25.8L33.8 45H54V50A4 4 0 0 1 50 54H14A4 4 0 0 1 10 50Z" fill="#6c8cf5" />
</svg>

<style>
	.mark {
		width: 20px;
		height: 20px;
		flex: none;
	}
	.big {
		width: 28px;
		height: 28px;
	}
</style>
