<script lang="ts">
	import { page } from '$app/state';
	import type { LayoutProps } from './$types';

	let { children }: LayoutProps = $props();
</script>

<!-- A page of its own per session: an open dialog or the numbers of one session must
     never stand there while the buttons already act on the next one. -->
{#key page.params.id}
	{@render children()}
{/key}
