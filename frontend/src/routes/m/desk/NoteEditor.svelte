<script lang="ts">
	// One note in the editor: autosave, conflicts and live updates
	// (issue #25, decisions 16 to 18). Markdown is never reformatted here.
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { onMount, tick, untrack } from 'svelte';
	import { beforeNavigate, goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api, ApiError } from '#lib/api.ts';
	import { askDiscard } from '#lib/ask.svelte.ts';
	import Dialog from '#lib/components/Dialog.svelte';
	import Menu from '#lib/components/Menu.svelte';
	import { onReconnect, subscribe } from '#lib/events.svelte.ts';
	import { sketchpad, type SketchCard, type SketchRequest } from '#lib/sketches.svelte.ts';
	import { setTitle } from '#lib/title.svelte.ts';
	import { saveLabel, type SaveState } from '#lib/savestate.ts';
	import { toast } from '#lib/toast.svelte.ts';
	import { ui } from '#lib/ui.svelte.ts';
	import { backLabel, goBack, openedFrom } from './back';
	import DeskHeader from './DeskHeader.svelte';
	import type { Editor } from './editor';
	import { CLIENT, fieldsOf, sketchMarkdown, type DeskSettings, type Entry, type Fields, type Project } from './model';
	import Properties from './Properties.svelte';
	import SketchPicker from './SketchPicker.svelte';

	let { id, day, oncreated }: { id: string; day?: string; oncreated?: (id: string) => void } = $props();

	const blank = (): Fields => ({
		title: '',
		type: '',
		customer: '',
		ticket: '',
		person: '',
		status: 'active',
		project: false,
		in_project: null,
		starred: false,
		follow_up: null,
		body: ''
	});

	let entry = $state<Entry | null>(null);
	let fields = $state<Fields>(blank());
	let settings = $state<DeskSettings>({ types: [], vim: false });
	let customers = $state<string[]>([]);
	let projects = $state<Project[]>([]);
	let editor = $state.raw<Editor>();
	let status = $state<SaveState>('saved');
	let conflict = $state<'' | 'changed' | 'deleted'>('');
	let failure = $state('');
	let missing = $state(false);
	let confirmDelete = $state(false);
	let titleInput = $state<HTMLInputElement>();
	let picking = $state(false);
	let leaving = false;
	const from = openedFrom(page.url);

	let timer: ReturnType<typeof setTimeout> | undefined;
	let dirtySince = 0;
	let saving: Promise<void> | null = null;
	let again = false;
	// Revisions this tab wrote; their events are not news (decision 18). Not UI state.
	// eslint-disable-next-line svelte/prefer-svelte-reactivity
	const acknowledged = new Set<number>();

	const snapshot = (): Fields => fieldsOf({ ...fields, body: editor?.text() ?? fields.body });
	const same = (a: Fields, b: Fields) => JSON.stringify(a) === JSON.stringify(b);

	function edited() {
		failure = '';
		status = 'unsaved';
		if (conflict) return;
		if (!dirtySince) dirtySince = Date.now();
		clearTimeout(timer);
		// 1 s after the last change, and at the latest every 10 s while typing.
		const wait = Math.max(0, Math.min(1000, dirtySince + 10_000 - Date.now()));
		timer = setTimeout(() => void save(), wait);
	}

	function save(): Promise<void> {
		if (saving) {
			again = true;
			return saving;
		}
		if (conflict || !editor) return Promise.resolve();
		clearTimeout(timer);
		reloadSequence++;
		const sent = snapshot();
		const started = dirtySince;
		dirtySince = 0;
		status = 'saving';
		saving = (async () => {
			try {
				const body = { ...sent, client: CLIENT };
				if (day) {
					entry = await api.put<Entry | null>(`/api/m/desk/daily/${day}`, {
						body: sent.body, client: CLIENT, id: entry?.id, revision: entry?.revision ?? 0
					});
				} else if (entry) {
					const saved = await api.put<Entry>(`/api/m/desk/entries/${entry.id}`, {
						...body,
						revision: entry.revision
					});
					acknowledged.add(saved.revision);
					entry = { ...entry, ...saved };
				} else {
					const created = await api.post<Entry>('/api/m/desk/entries', body);
					acknowledged.add(created.revision);
					entry = { ...created, members: [], parent: null };
					oncreated?.(created.id);
					void goto(`/m/desk/note/${created.id}`, { replace: true, reset: false });
					void loadMeta();
				}
				if (same(snapshot(), sent)) status = 'saved';
				else edited();
			} catch (e) {
				status = 'unsaved';
				dirtySince = started || Date.now();
				if (e instanceof ApiError && e.status === 409) conflict = 'changed';
				else if (e instanceof ApiError && e.status === 404) conflict = 'deleted';
				else failure = e instanceof ApiError ? e.message : tr.common.savingFailed;
			} finally {
				saving = null;
			}
			if (again) {
				again = false;
				if (status !== 'saved') await save();
			}
		})();
		return saving;
	}

	function setField<K extends keyof Fields>(key: K, value: Fields[K]) {
		fields[key] = value;
		edited();
	}

	export function focus(line?: number) {
		if (line === undefined) editor?.focus();
		else editor?.reveal(line);
	}

	/** Saves pending edits; false while a conflict or an error keeps them local. */
	export async function settle(): Promise<boolean> {
		if (status !== 'saved' || saving) await save();
		return status === 'saved';
	}

	/** Takes over what the task list changed on the server and keeps text typed since.
	 *  Null: the note is gone, because its last task was moved or deleted. */
	export function adopt(stored: Entry | null) {
		if (conflict) return;
		// The note was created or emptied, or another tab was faster: load the stored
		// version, or report the conflict.
		if (!entry || stored?.id !== entry.id || stored.revision !== entry.revision + 1) return void reload(true);
		const before = entry.body;
		entry = { ...entry, ...stored };
		if (!editor?.repeat(before, stored.body)) conflict = 'changed';
	}

	async function fetchEntry(): Promise<Entry | null> {
		try {
			if (day) return await api.get<Entry | null>(`/api/m/desk/daily/${day}`);
			return await api.get<Entry>(`/api/m/desk/entries/${entry?.id ?? id}`);
		} catch (e) {
			if (e instanceof ApiError && e.status === 404) return null;
			throw e;
		}
	}

	let reloadSequence = 0;

	/** Takes the stored version and drops local edits. */
	async function reload(automatic = false) {
		const request = ++reloadSequence;
		const current = await fetchEntry();
		if (request !== reloadSequence) return;
		if (automatic && status !== 'saved') {
			conflict = current ? 'changed' : 'deleted';
			return;
		}
		if (!current && !day) {
			conflict = 'deleted';
			return;
		}
		if (automatic && confirmDelete) {
			// The question was about the version before.
			confirmDelete = false;
			toast(tr.desk.theNoteWasJustChanged);
		}
		entry = current;
		fields = current ? fieldsOf(current) : blank();
		editor?.replace(current?.body ?? '');
		conflict = '';
		failure = '';
		status = 'saved';
		dirtySince = 0;
		clearTimeout(timer);
	}

	/** Overwrites the stored version with this one, on purpose. */
	async function keepMine() {
		const current = await fetchEntry();
		if (!current) {
			conflict = 'deleted';
			return;
		}
		entry = current;
		conflict = '';
		await save();
	}

	async function saveAsNew() {
		entry = null;
		conflict = '';
		await save();
	}

	async function discard() {
		leaving = true;
		await goto('/m/desk/notes');
	}

	/** Members and project of this note, which other notes change. */
	async function loadMeta() {
		const current = entry && (await fetchEntry());
		if (current && entry && current.id === entry.id) {
			entry.members = current.members;
			entry.parent = current.parent;
		}
	}

	async function loadChoices() {
		if (day) {
			settings = await api.get<DeskSettings>('/api/m/desk/settings');
			return;
		}
		[settings, customers, projects] = await Promise.all([
			api.get<DeskSettings>('/api/m/desk/settings'),
			api.get<string[]>('/api/m/desk/customers'),
			api.get<Project[]>('/api/m/desk/projects')
		]);
	}

	let metaTimer: ReturnType<typeof setTimeout> | undefined;
	function onChanged(data: unknown) {
		if (data && typeof data === 'object' && 'imported' in data) {
			void onReconnected();
			return;
		}
		const event = data as { id: string; revision?: number; client: string; deleted?: boolean; day?: string };
		if (day) {
			if (event.client === CLIENT || (event.day !== day && event.id !== entry?.id)) return;
			if (status === 'saved' && !saving) void reload(true);
			else conflict = event.deleted ? 'deleted' : 'changed';
			return;
		}
		if (!entry) return;
		if (event.id !== entry.id) {
			clearTimeout(metaTimer);
			metaTimer = setTimeout(() => {
				void loadMeta();
				void loadChoices();
			}, 300);
			return;
		}
		if (event.client === CLIENT || (event.revision && acknowledged.has(event.revision))) return;
		if (event.deleted) conflict = 'deleted';
		else if (status === 'saved' && !saving) void reload(true);
		else conflict = 'changed';
	}

	async function onReconnected() {
		void loadChoices();
		if (day) {
			const latest = await fetchEntry();
			if (latest?.id !== entry?.id || latest?.revision !== entry?.revision) {
				if (status === 'saved' && !saving) await reload(true);
				else conflict = latest ? 'changed' : 'deleted';
			}
			return;
		}
		if (!entry) return;
		const current = await fetchEntry();
		if (!current) conflict = 'deleted';
		else if (current.revision !== entry.revision) {
			if (status === 'saved' && !saving) await reload(true);
			else conflict = 'changed';
		} else void loadMeta();
	}

	async function remove() {
		if (!entry) return;
		try {
			await api.del(`/api/m/desk/entries/${entry.id}?revision=${entry.revision}&client=${CLIENT}`);
			confirmDelete = false;
			leaving = true;
			toast(tr.desk.noteDeleted);
			await goto('/m/desk/notes');
		} catch (e) {
			confirmDelete = false;
			if (e instanceof ApiError && e.status === 409) conflict = 'changed';
			else if (e instanceof ApiError && e.status === 404) conflict = 'deleted';
			else toast(e instanceof ApiError ? e.message : tr.common.deletingFailed);
		}
	}

	let sketch: SketchRequest | null = null;

	/** Opens a sketch on top of this note; without an ID a new one, which the note then shows. */
	function openSketch(id: string | null) {
		sketch = {
			id,
			customer: fields.customer,
			back: day ? tr.desk.backToTheDailyNote : tr.desk.backToTheNote,
			oncreated: (created) => editor?.insertBlock(sketchMarkdown(created)),
			onclosed: () => void tick().then(() => editor?.focus())
		};
		sketchpad.open(sketch);
	}

	function openLink(target: string) {
		if (target.startsWith('sketch:')) openSketch(target.slice(7));
		else if (target.startsWith('desk:')) void goto(`/m/desk/note/${encodeURIComponent(target.slice(5))}`);
		else window.open(target, '_blank', 'noopener,noreferrer');
	}

	function mount(parent: HTMLElement) {
		let gone = false;
		let created: Editor | undefined;
		untrack(() => {
			void Promise.all([
				id === 'new' ? Promise.resolve(null) : fetchEntry(),
				import('./editor'),
				loadChoices()
			])
				.then(async ([loaded, { createEditor }]) => {
					const vimMode = settings.vim ? (await import('./vim')).vimMode() : [];
					if (gone) return;
					// Imported links can also address a daily note by UUID.
					if (!day && loaded?.date) {
						await goto(`/m/desk?day=${loaded.date}`, { replace: true });
						return;
					}
					if (!day && id !== 'new' && !loaded) {
						missing = true;
						return;
					}
					if (loaded) {
						entry = loaded;
						fields = fieldsOf(loaded);
					}
					created = createEditor({
						parent,
						daily: Boolean(day),
						body: fields.body,
						vimMode,
						onchange: edited,
						onerror: (text) => toast(text),
						onlink: openLink
					});
					editor = created;
					// Existing notes open for reading; the first click or Tab starts editing.
					// A task opens its note at its line (decision 26b).
					await tick();
					const line = page.url.searchParams.get('line');
					if (line !== null && /^\d+$/.test(line)) created.reveal(Number(line));
					else if (day && page.url.searchParams.get('focus') === 'daily') created.focus();
					else if (!loaded) titleInput?.focus();
				})
				.catch((e: unknown) => (failure = e instanceof ApiError ? e.message : tr.common.loadingFailed));
		});
		return () => {
			gone = true;
			if (sketch) sketchpad.close(sketch);
			editor = undefined;
			created?.destroy();
		};
	}

	onMount(() => {
		const offChanged = subscribe(['desk.changed'], onChanged);
		const offSettings = subscribe(['desk.settings'], () =>
			void loadChoices().then(() => editor?.setVim(settings.vim))
		);
		const offReconnect = onReconnect(() => void onReconnected());
		return () => {
			clearTimeout(timer);
			clearTimeout(metaTimer);
			offChanged();
			offSettings();
			offReconnect();
		};
	});

	$effect(() => setTitle(() => day ? tr.desk.dashboardDesk : `${fields.title.trim() || (entry ? tr.common.untitled : tr.desk.newNote)} – Desk`));

	// In-app navigation waits for a pending save (decision 16).
	beforeNavigate((nav) => {
		if (nav.type === 'leave' || leaving || !nav.to) return;
		// Back only closes the sketch on top of the note.
		if (sketchpad.request && nav.type === 'popstate') return;
		if (entry && nav.to.url.pathname === `/m/desk/note/${entry.id}`) return;
		if (status === 'saved' && !saving) return;
		nav.cancel();
		const target = nav.to.url;
		// Back and forward stay a step in the history, so the list there restores its state.
		const steps = nav.type === 'popstate' ? nav.delta : undefined;
		const go = () => {
			if (steps) history.go(steps);
			else void goto(target);
		};
		if (conflict) {
			void askDiscard().then((yes) => {
				if (!yes) return;
				leaving = true;
				go();
			});
			return;
		}
		void save().then(() => status === 'saved' && go());
	});
</script>

<svelte:window
	onbeforeunload={(event: BeforeUnloadEvent) => {
		if (status !== 'saved' || saving) event.preventDefault();
	}}
/>

{#snippet sketchMenu()}
	<Menu
		title={tr.desk.insertSketch}
		icon="sketch"
		label={tr.common.sketch}
		items={[
			{ label: tr.desk.drawANewOne, icon: 'plus', action: () => openSketch(null) },
			{ label: tr.desk.chooseAnExistingOne, icon: 'search', action: () => (picking = true) }
		]}
	/>
{/snippet}

{#if day}
	<div class="daily-state">
		{#if failure}<span class="err" role="alert">{failure}</span>{/if}
		<span class="state savestate" class:dirty={status !== 'saved'} role="status">{saveLabel(status)}</span>
		{#if editor && !conflict}{@render sketchMenu()}{/if}
	</div>
{:else}
	<DeskHeader details>
		{#snippet trail()}
			<span class="sep">›</span>
			{#if from}
				<button type="button" class="back" onclick={() => goBack(from)}>{backLabel(from)}</button>
			{:else}
				<a href="/m/desk/notes">{tr.common.notes}</a>
			{/if}
			<span class="sep">›</span>
			<b>{fields.title.trim() || (entry ? tr.common.untitled : tr.desk.newNote)}</b>
		{/snippet}
		{#snippet tools()}
			{#if failure}<span class="err" role="alert">{failure}</span>{/if}
			<span class="state savestate" class:dirty={status !== 'saved'} role="status">{saveLabel(status)}</span>
			{#if editor && !conflict}{@render sketchMenu()}{/if}
			{#if entry}
				<Menu
					title={tr.common.moreActions}
					items={[{ label: tr.common.delete, icon: 'trash', danger: true, action: () => (confirmDelete = true) }]}
				/>
			{/if}
		{/snippet}
	</DeskHeader>
{/if}

{#if conflict}
	<div class="banner" role="alert">
		{#if conflict === 'changed'}
			<span>{tr.desk.thisNoteWasChangedElsewhere}</span>
			<button type="button" class="btn out" onclick={() => reload()}>{tr.common.reload}</button>
			<button type="button" class="btn pri" onclick={keepMine}>{tr.desk.keepMyVersion}</button>
		{:else}
			<span>{tr.desk.thisNoteWasDeletedElsewhere}</span>
			<button type="button" class="btn out" onclick={() => day ? reload() : discard()}>{tr.common.discard}</button>
			<button type="button" class="btn pri" onclick={saveAsNew}>{tr.desk.saveAsANewNote}</button>
		{/if}
	</div>
{/if}

{#if day}
	<div class="editor journal" {@attach mount}></div>
{:else if missing}
	<div class="page">
		<div class="gone">
			<h1>{tr.desk.noteNotFound}</h1>
			<p class="s">{tr.common.itWasDeletedOrThe}</p>
			<a class="btn out" href="/m/desk/notes">{tr.desk.goToNotes}</a>
		</div>
	</div>
{:else}
	<div class="work">
		<div class="doc">
			<input
				bind:this={titleInput}
				class="title"
				value={fields.title}
				oninput={(e) => setField('title', e.currentTarget.value)}
				onkeydown={(e) => {
					if (e.key === 'Enter' || (e.key === 'ArrowDown' && !e.altKey)) {
						e.preventDefault();
						editor?.focus();
					}
				}}
				placeholder={tr.common.title}
				aria-label={tr.common.title}
				maxlength="300"
				spellcheck="false"
			/>
			<div class="editor" {@attach mount}></div>
		</div>
		{#if ui.detailsOpen}
			<Properties
				{entry}
				{fields}
				types={settings.types}
				{customers}
				{projects}
				onfield={setField}
			/>
		{/if}
	</div>
{/if}

<SketchPicker bind:open={picking} onpick={(chosen: SketchCard) => editor?.insertBlock(sketchMarkdown(chosen))} />

<Dialog bind:open={confirmDelete} title={tr.desk.deleteNote}>
	{@const name = fields.title.trim() || tr.common.untitled}
	<p class="s">
		{tr.desk.willBeDeletedPermanentlyOlder(name)}
	</p>
	{#snippet actions()}
		<button type="button" class="btn out" onclick={() => (confirmDelete = false)}>{tr.common.cancel}</button>
		<button type="button" class="btn danger" onclick={remove}>{tr.common.delete}</button>
	{/snippet}
</Dialog>

<style>
	.daily-state {
		display: flex;
		align-items: center;
		justify-content: flex-end;
		gap: 8px;
		padding-top: 6px;
		font-size: 12px;
		padding-bottom: 4px;
	}
	.journal :global(.cm-time) {
		display: inline-block;
		margin-left: -60px;
		width: 60px;
		font-variant-numeric: tabular-nums;
		font-size: 12px;
		color: var(--soft);
	}
	/* The daily note shares its column with the projects. */
	.journal :global(.cm-sketch img) {
		max-height: 280px;
	}
	.journal :global(.cm-content) {
		padding: 12px 12px 100px 64px;
		margin: 0;
	}
	.sep {
		color: var(--soft);
	}
	.back {
		color: var(--soft);
		font-weight: 500;
	}
	.back:hover {
		color: var(--ink);
	}
	.state {
		color: var(--soft);
		white-space: nowrap;
		margin-right: 4px;
	}
	.state.dirty {
		color: var(--soft);
	}
	.err {
		color: var(--critical);
		margin-right: 8px;
	}
	.banner {
		display: flex;
		align-items: center;
		gap: 10px;
		padding: 8px 20px;
		background: color-mix(in srgb, var(--warn) 14%, var(--surface));
		border-bottom: 1px solid color-mix(in srgb, var(--warn) 40%, transparent);
	}
	.banner span {
		flex: 1;
		font-weight: 500;
	}
	.work {
		flex: 1;
		min-height: 0;
		display: flex;
	}
	.doc {
		flex: 1;
		min-width: 0;
		display: flex;
		flex-direction: column;
	}
	.title {
		width: 100%;
		max-width: 832px;
		margin: 0 auto;
		padding: 28px 56px 4px;
		border: 0;
		outline: 0;
		background: none;
		font-size: 18px;
		font-weight: 600;
		letter-spacing: var(--tracking-heading);
		color: var(--ink);
	}
	.title::placeholder {
		color: var(--soft);
	}
	.editor {
		flex: 1;
		min-height: 0;
	}
	.editor :global(.cm-content) {
		padding-top: 12px;
	}
	.gone {
		max-width: 520px;
		margin: 80px auto;
		display: flex;
		flex-direction: column;
		align-items: flex-start;
		gap: 12px;
	}
</style>
