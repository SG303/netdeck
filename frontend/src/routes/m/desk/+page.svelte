<script lang="ts">
	// Throwaway editor spike for issue #25 (stage 0): one note behind a stub API.
	import { tick, untrack } from 'svelte';
	import { goto } from '$app/navigation';
	import { api } from '#lib/api.ts';
	import PageHeader from '#lib/components/PageHeader.svelte';
	import Switch from '#lib/components/Switch.svelte';
	import { desk } from '#lib/desk.svelte.ts';
	import { setTitle } from '#lib/title.svelte.ts';
	import type { Editor } from './editor';

	const NOTE = '/api/m/desk/note';
	const VIM = 'netdeck.desk.vim';

	let editor = $state.raw<Editor>();
	let error = $state('');
	let status = $state<'Gespeichert' | 'Speichert …' | 'Nicht gespeichert'>('Gespeichert');
	let vim = $state(readVim());
	let timer: ReturnType<typeof setTimeout> | undefined;
	let saving = false;

	function readVim(): boolean {
		try {
			return localStorage.getItem(VIM) === '1';
		} catch {
			return false;
		}
	}

	function setVim(on: boolean) {
		editor?.setVim(on);
		editor?.focus();
		try {
			localStorage.setItem(VIM, on ? '1' : '0');
		} catch {
			// storage unavailable: keep the mode for this visit only
		}
	}

	function changed() {
		error = '';
		status = 'Nicht gespeichert';
		clearTimeout(timer);
		timer = setTimeout(() => void save(), 1000);
	}

	async function save() {
		if (!editor || saving) return;
		const body = editor.text();
		saving = true;
		status = 'Speichert …';
		try {
			await api.put(NOTE, { body });
			saving = false;
			if (editor.text() === body) status = 'Gespeichert';
			else changed();
		} catch (e) {
			saving = false;
			status = 'Nicht gespeichert';
			error = e instanceof Error ? e.message : 'Speichern fehlgeschlagen.';
		}
	}

	function openLink(target: string) {
		if (target.startsWith('desk:')) void goto(`/m/desk?note=${encodeURIComponent(target.slice(5))}`);
		else window.open(target, '_blank', 'noopener,noreferrer');
	}

	function mount(parent: HTMLElement) {
		let gone = false;
		let created: Editor | undefined;
		untrack(() => {
			setTitle('Desk – netdeck');
			// The editor bundle is only loaded on this page.
			void Promise.all([api.get<{ body: string }>(NOTE), import('./editor')])
				.then(([note, { createEditor }]) => {
					if (gone) return;
					created = createEditor({
						parent,
						body: note.body,
						vim,
						onchange: changed,
						onerror: (text) => (error = text),
						onlink: openLink
					});
					editor = created;
				})
				.catch((e: unknown) => (error = e instanceof Error ? e.message : 'Laden fehlgeschlagen.'));
		});
		return () => {
			gone = true;
			clearTimeout(timer);
			if (status !== 'Gespeichert') void save();
			created?.destroy();
		};
	}

	// Alt+Q: an open dialog closes first and would otherwise take the focus back.
	$effect(() => {
		if (!editor || !desk.focus) return;
		const target = editor;
		desk.focus = false;
		void tick().then(() => target.focus());
	});
</script>

<svelte:window
	onbeforeunload={(event: BeforeUnloadEvent) => {
		if (status !== 'Gespeichert') event.preventDefault();
	}}
/>

<PageHeader>
	{#snippet crumbs()}<b>Desk</b>{/snippet}
	{#snippet actions()}
		{#if error}<span class="err" role="alert">{error}</span>{/if}
		<span class="state" role="status">{status}</span>
		<span class="vim">Vim-Modus <Switch bind:checked={vim} label="Vim-Modus" onchange={setVim} /></span>
	{/snippet}
</PageHeader>
<div class="editor" {@attach mount}></div>

<style>
	.editor {
		flex: 1;
		min-height: 0;
	}
	.state,
	.vim {
		color: var(--t2);
		white-space: nowrap;
	}
	.vim {
		display: inline-flex;
		align-items: center;
		gap: 8px;
		margin-left: 12px;
	}
	.err {
		color: var(--down);
		margin-right: 12px;
	}
</style>
