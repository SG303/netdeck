<script lang="ts">
	// One sketch on the canvas: autosave, versions, conflicts and live updates (issue #54).
	import { locale, tr } from '#lib/i18n/index.svelte.ts';
	import { onMount, untrack } from 'svelte';
	import { beforeNavigate, goto } from '$app/navigation';
	import { api, ApiError } from '#lib/api.ts';
	import { askDiscard } from '#lib/ask.svelte.ts';
	import Dialog from '#lib/components/Dialog.svelte';
	import Icon from '#lib/components/Icon.svelte';
	import Menu from '#lib/components/Menu.svelte';
	import PageHeader from '#lib/components/PageHeader.svelte';
	import { onReconnect, subscribe } from '#lib/events.svelte.ts';
	import { plural } from '#lib/format.ts';
	import { needPreview, sketchpad, type SketchRequest } from '#lib/sketches.svelte.ts';
	import { setTitle } from '#lib/title.svelte.ts';
	import { saveLabel, type SaveState } from '#lib/savestate.ts';
	import { toast } from '#lib/toast.svelte.ts';
	import type { Editor, Style } from './editor';
	import { loadEditor } from './load';
	import { CLIENT, defaultTitle, fileName, newId, newSession, type Entry, type Saved } from './model';
	import { theme } from '#lib/theme.svelte.ts';
	import Versions from './Versions.svelte';

	let {
		id,
		oncreated,
		pad
	}: {
		id: string;
		oncreated?: (sketch: { id: string; title: string }) => void;
		/** Set when the sketch lies on top of another page. */
		pad?: SketchRequest;
	} = $props();

	interface Note {
		id: string;
		kind: string;
		title: string;
		date: string | null;
	}


	let entry = $state.raw<Omit<Saved, 'files'> | null>(null);
	let title = $state(defaultTitle());
	let customer = $state(untrack(() => pad?.customer ?? ''));
	let customers = $state.raw<string[]>([]);
	let editor = $state.raw<Editor>();
	let status = $state<SaveState>('saved');
	let conflict = $state<'' | 'changed' | 'deleted'>('');
	let failure = $state('');
	let missing = $state(false);
	let versionsOpen = $state(false);
	// An earlier state is on its way and replaces the drawing: anything added now would be lost.
	let restoring = $state(false);
	let confirmDelete = $state(false);
	let notes = $state.raw<Note[]>([]);
	let leaving = false;
	// A new sketch has its ID from the start, but exists only from the first save.
	let own = untrack(() => (id === 'new' ? newId() : id));

	const session = newSession();
	// Images netdeck has for the stored state; all others are sent with the next save.
	let known: Record<string, string> = {};
	let stored = '';
	let timer: ReturnType<typeof setTimeout> | undefined;
	let notesTimer: ReturnType<typeof setTimeout> | undefined;
	let dirtySince = 0;
	let saving: Promise<void> | null = null;
	let reloads = 0;
	// False once: a copy made on top of a note does not go into the note.
	let announce = true;

	const current = () => JSON.stringify([title.trim(), customer.trim(), editor?.fingerprint()]);
	const settled = () => status === 'saved' && !saving;

	function edited() {
		if (!editor || current() === stored) return;
		// An empty sheet is not worth storing, whatever its title says.
		if (!entry && editor.isEmpty()) return;
		failure = '';
		status = 'unsaved';
		if (conflict) return;
		if (!dirtySince) dirtySince = Date.now();
		clearTimeout(timer);
		// 1 s after the last change, and at the latest every 10 s while drawing.
		const wait = Math.max(0, Math.min(1000, dirtySince + 10_000 - Date.now()));
		timer = setTimeout(() => void save(), wait);
	}

	function adopt(saved: Saved) {
		const { files, ...rest } = saved;
		entry = rest;
		known = files;
	}

	async function store(): Promise<void> {
		if (!editor) return;
		const sent = current();
		const started = dirtySince;
		dirtySince = 0;
		status = 'saving';
		try {
			const body = { title, customer, session, client: CLIENT, ...(await editor.drawing(known)) };
			if (entry) {
				adopt(await api.put<Saved>(`/api/m/sketch/entries/${entry.id}`, { ...body, revision: entry.revision }));
			} else if (!body.elements.length) {
				status = 'saved';
				return;
			} else {
				adopt(await api.post<Saved>('/api/m/sketch/entries', { ...body, id: own }));
				const made = { id: own, title };
				if (announce) (pad?.oncreated ?? oncreated)?.(made);
				announce = true;
				if (!pad && editor) await goto(`/m/sketch/${entry!.id}`, { replace: true, reset: false });
			}
			stored = sent;
			failure = '';
			status = 'saved';
			edited();
		} catch (e) {
			status = 'unsaved';
			dirtySince = started || Date.now();
			known = {};
			if (e instanceof ApiError && e.status === 409) conflict = 'changed';
			else if (e instanceof ApiError && e.status === 404) conflict = 'deleted';
			else failure = e instanceof ApiError ? e.message : tr.common.savingFailed;
		}
	}

	async function save(): Promise<void> {
		// A running save may have missed the latest change: wait for it, then look again.
		while (saving) await saving;
		clearTimeout(timer);
		if (conflict || status === 'saved') return;
		saving = store().finally(() => (saving = null));
		await saving;
	}

	/** Saves what is pending, also what was drawn during the save. */
	async function settle(): Promise<boolean> {
		for (let i = 0; i < 3 && !settled() && !conflict && !failure; i++) await save();
		return settled();
	}

	async function fetchEntry(): Promise<Entry | null> {
		try {
			return await api.get<Entry>(`/api/m/sketch/entries/${own}`);
		} catch (e) {
			if (e instanceof ApiError && e.status === 404) return null;
			throw e;
		}
	}

	function takeOver(loaded: Entry) {
		const { scene, preview, ...rest } = loaded;
		needPreview({ id: loaded.id, modified: loaded.modified, preview });
		adopt({ ...rest, files: Object.fromEntries(Object.entries(scene.files).map(([file, image]) => [file, image.name])) });
		title = loaded.title;
		customer = loaded.customer;
	}

	async function show(loaded: Entry, still = () => true) {
		if (!(await editor!.show(loaded.scene, still))) {
			conflict = 'changed';
			return;
		}
		takeOver(loaded);
		stored = current();
		conflict = '';
		failure = '';
		status = 'saved';
		dirtySince = 0;
		clearTimeout(timer);
	}

	/** Loads the stored state. On its own (`automatic`) it never drops local changes. */
	async function reload(automatic = false) {
		const mine = ++reloads;
		try {
			const loaded = await fetchEntry();
			if (mine !== reloads) return;
			if (automatic && loaded?.revision === entry?.revision) return;
			if (automatic && loaded && confirmDelete) {
				// The question was about the version before.
				confirmDelete = false;
				toast(tr.sketch.theSketchWasJustChanged);
			}
			if (!loaded) conflict = 'deleted';
			else await show(loaded, () => !automatic || settled());
		} catch (e) {
			failure = e instanceof Error ? e.message : tr.common.loadingFailed;
		}
	}

	/** Stores this drawing as a copy, or again under its own ID after it was deleted elsewhere,
	 *  so the notes that show it find it again. */
	async function saveAsNew(copy: boolean) {
		entry = null;
		known = {};
		conflict = '';
		if (copy) {
			own = newId();
			title = tr.sketch.copy(title.trim() || tr.common.untitled);
		}
		if (pad) announce = false;
		status = 'unsaved';
		await save();
		if (settled()) toast(copy ? tr.sketch.savedAsACopy : tr.sketch.keepSketch);
	}

	async function discard() {
		leaving = true;
		if (pad) sketchpad.close(pad);
		else await goto('/m/sketch');
	}

	/** Back to the page below. */
	async function close() {
		if (!conflict && !failure) await settle();
		if (!settled() && !(await askDiscard())) return;
		await discard();
	}

	/** Saves what is pending when the page goes away without asking, for example because netdeck stopped. */
	function flush() {
		if (!editor || leaving || conflict || status !== 'unsaved') return;
		// The canvas is about to go: take the drawing now, with all its images.
		const drawing = editor.drawing({});
		const running = saving;
		const fields = { title, customer, session, client: CLIENT };
		void (async () => {
			await running;
			const body = { ...fields, ...(await drawing) };
			if (entry) await api.put(`/api/m/sketch/entries/${own}`, { ...body, revision: entry.revision });
			else if (body.elements.length) {
				await api.post('/api/m/sketch/entries', { ...body, id: own });
				(pad?.oncreated ?? oncreated)?.({ id: own, title });
			}
		})().catch(() => toast(tr.sketch.couldNotBeSaved(fields.title)));
	}

	async function loadNotes() {
		notes = await api.get<Note[]>(`/api/m/desk/sketches/${own}/notes`).catch(() => []);
	}

	async function restore(version: number) {
		if (restoring) return;
		// Locked before the pending changes are saved, so nothing slips in between.
		restoring = true;
		editor?.lock(true);
		try {
			if (!(await settle()) || !entry) return;
			const body = { version, revision: entry.revision, client: CLIENT };
			await show(await api.post<Entry>(`/api/m/sketch/entries/${entry.id}/restore`, body));
			toast(tr.sketch.stateRestored);
		} catch (e) {
			if (e instanceof ApiError && e.status === 409) conflict = 'changed';
			else toast(e instanceof ApiError ? e.message : tr.sketch.restoringFailed);
		} finally {
			restoring = false;
			editor?.lock(false);
		}
	}

	async function remove() {
		confirmDelete = false;
		if (!entry) return;
		clearTimeout(timer);
		while (saving) await saving;
		try {
			await api.del(`/api/m/sketch/entries/${entry.id}?revision=${entry.revision}&client=${CLIENT}`);
			toast(tr.common.sketchDeleted);
			await discard();
		} catch (e) {
			if (e instanceof ApiError && e.status === 409) conflict = 'changed';
			else if (e instanceof ApiError && e.status === 404) conflict = 'deleted';
			else toast(e instanceof ApiError ? e.message : tr.common.deletingFailed);
		}
	}

	function saveFile() {
		if (!editor) return;
		const url = URL.createObjectURL(new Blob([editor.file()], { type: 'application/json' }));
		const link = document.createElement('a');
		link.href = url;
		link.download = `${fileName(title)}.excalidraw`;
		link.click();
		setTimeout(() => URL.revokeObjectURL(url), 10_000);
	}

	function onChanged(data: unknown) {
		const event = data as { id: string; client: string; deleted?: boolean };
		if (!entry || event.id !== entry.id || event.client === CLIENT) return;
		if (event.deleted) conflict = 'deleted';
		else void reload(true);
	}

	function onReconnected() {
		if (failure) {
			failure = '';
			void save();
		} else if (entry) void reload(true);
	}

	let savingStyle = false;

	async function saveStyle(reset: boolean) {
		if (!editor || savingStyle) return;
		savingStyle = true;
		try {
			await api.put('/api/m/sketch/style', reset ? {} : editor.style());
			if (reset) editor?.resetStyle();
			toast(reset ? tr.sketch.defaultReset : tr.sketch.drawingStyleSavedAsDefault);
		} catch (e) {
			toast(e instanceof ApiError ? e.message : tr.sketch.theDefaultCouldNotBe);
		} finally {
			savingStyle = false;
		}
	}

	async function loadLibrary(): Promise<unknown[]> {
		return api.get<unknown[]>('/api/m/sketch/library');
	}

	/** Known customers of the sketches and of Desk, for consistent names. */
	async function loadCustomers() {
		const names = await Promise.all([
			api.get<string[]>('/api/m/sketch/customers'),
			api.get<string[]>('/api/m/desk/customers').catch(() => [])
		]);
		customers = [...new Set(names.flat())].sort((a, b) => a.localeCompare(b, locale()));
	}

	function mount(target: HTMLElement) {
		let gone = false;
		let created: Editor | undefined;
		const open = async () => {
			const [loaded, library, style, { mount: mountEditor }] = await Promise.all([
				id === 'new' ? null : fetchEntry(),
				loadLibrary(),
				api.get<Style>('/api/m/sketch/style'),
				loadEditor()
			]);
			if (gone) return;
			if (id !== 'new' && !loaded) {
				missing = true;
				return;
			}
			created = await mountEditor(target, {
				theme: theme(),
				name: fileName(loaded?.title ?? title),
				scene: loaded?.scene ?? null,
				library,
				style,
				onchange: edited,
				onlibrary: (items) =>
					void api
						.put('/api/m/sketch/library', { items, client: CLIENT })
						.catch((e: unknown) => toast(e instanceof ApiError ? e.message : tr.sketch.libraryNotSaved))
			});
			if (gone) {
				created.destroy();
				return;
			}
			if (loaded) takeOver(loaded);
			editor = created;
			stored = current();
		};
		untrack(() => {
			void loadCustomers().catch(() => {});
			void loadNotes();
			open().catch((e: unknown) => (failure = e instanceof Error ? e.message : tr.common.loadingFailed));
		});
		return () => {
			gone = true;
			flush();
			editor = undefined;
			created?.destroy();
		};
	}

	onMount(() => {
		const offs = [
			subscribe(['sketch.changed'], onChanged),
			subscribe(['sketch.library'], (data) => {
				if ((data as { client: string }).client === CLIENT) return;
				void loadLibrary().then((items) => editor?.setLibrary(items));
			}),
			subscribe(['desk.changed'], () => {
				clearTimeout(notesTimer);
				notesTimer = setTimeout(() => void loadNotes(), 300);
			}),
			onReconnect(onReconnected)
		];
		return () => {
			clearTimeout(timer);
			clearTimeout(notesTimer);
			offs.forEach((off) => off());
		};
	});

	$effect(() => editor?.update(theme(), fileName(title)));
	$effect(() => {
		if (!pad) setTitle(() => tr.sketch.sketches2(title.trim() || tr.common.untitled));
	});

	// Leaving waits for a pending save, so a quick click away loses nothing.
	beforeNavigate((nav) => {
		if (nav.type === 'leave' || leaving || !nav.to) return;
		if (pad) {
			// Back leads to the page below, not away from it.
			if (nav.type === 'popstate') {
				nav.cancel();
				void close();
				return;
			}
			// The page below is new and gets its address with the first save: not a way out.
			if (nav.type === 'goto' && nav.from?.url.pathname.endsWith('/new')) return;
		}
		if (entry && nav.to.url.pathname === `/m/sketch/${entry.id}`) return;
		if (settled()) return;
		nav.cancel();
		const target = nav.to.url;
		const steps = nav.type === 'popstate' ? nav.delta : undefined;
		const go = () => {
			if (steps) history.go(steps);
			else void goto(target);
		};
		if (conflict || failure) {
			void askDiscard().then((yes) => {
				if (!yes) return;
				leaving = true;
				go();
			});
			return;
		}
		void settle().then((ok) => ok && go());
	});

	// Files go through netdeck, so the browser shortcuts of Excalidraw for them do the same.
	function onKey(event: KeyboardEvent) {
		if (!(event.ctrlKey || event.metaKey) || event.altKey) return;
		const key = event.key.toLowerCase();
		if (key !== 's' && key !== 'o') return;
		event.preventDefault();
		event.stopPropagation();
		if (key === 's' && event.shiftKey) saveFile();
		else if (key === 's') void save();
	}
</script>

<svelte:window
	onkeydowncapture={onKey}
	onbeforeunload={(event: BeforeUnloadEvent) => {
		if (!settled()) event.preventDefault();
	}}
/>

<PageHeader>
	{#snippet crumbs()}
		{#if pad}
			<button type="button" class="back" onclick={() => void close()}>{pad.back}</button>
		{:else}
			<a href="/m/sketch">{tr.common.sketches}</a>
		{/if}
		<span class="sep">›</span>
		{#if !missing}
			<input
				class="title"
				bind:value={title}
				oninput={edited}
				readonly={restoring}
				onkeydown={(e) => e.key === 'Enter' && editor?.focus()}
				placeholder={tr.common.untitled}
				aria-label={tr.common.title}
				maxlength="300"
				spellcheck="false"
			/>
			<input
				class="customer"
				bind:value={customer}
				oninput={edited}
				readonly={restoring}
				onkeydown={(e) => e.key === 'Enter' && editor?.focus()}
				list="sketch-customers"
				placeholder={tr.common.customer}
				aria-label={tr.common.customer}
				maxlength="200"
				spellcheck="false"
			/>
			<datalist id="sketch-customers">
				{#each customers as name (name)}<option value={name}></option>{/each}
			</datalist>
		{/if}
	{/snippet}
	{#snippet actions()}
		{#if !missing}
			{#if failure}
				<span class="err" role="alert">{failure}</span>
				{#if editor}<button type="button" class="btn out" onclick={() => ((failure = ''), void save())}>{tr.sketch.tryAgain}</button>{/if}
			{/if}
			{#if entry || status !== 'saved'}
				<span class="state savestate" class:dirty={status !== 'saved'} role="status">{saveLabel(status)}</span>
			{/if}
			{#if !pad && entry && notes.length}
				<Menu
					title={tr.sketch.notesWithThisSketch}
					icon="note"
					label={plural(notes.length, tr.sketch.note, tr.sketch.notes)}
					items={notes.map((note) => ({
						label: note.title,
						icon: note.kind === 'task' ? 'check' : note.date ? 'calendar' : 'note',
						action: () => void goto(note.date ? `/m/desk?day=${note.date}` : `/m/desk/note/${note.id}`)
					}))}
				/>
			{/if}
			<button
				type="button"
				class="btn"
				class:sel={versionsOpen}
				title={tr.sketch.earlierVersions}
				aria-label={tr.sketch.earlierVersions}
				aria-pressed={versionsOpen}
				onclick={() => (versionsOpen = !versionsOpen)}
			>
				<Icon name="clock" /><span class="wide">{tr.sketch.earlierVersions}</span>
			</button>
			<Menu
				title={tr.common.export}
				icon="download"
				items={[
					{ label: tr.sketch.imagePngSvg, icon: 'image', action: () => editor?.exportImage() },
					{ label: tr.sketch.excalidrawFile, icon: 'sketch', action: saveFile }
				]}
			/>
			<Menu
				title={tr.common.moreActions}
				items={[
					{ label: tr.sketch.saveAsDefault, icon: 'sketch', action: () => void saveStyle(false) },
					{ label: tr.sketch.resetDefault, icon: 'refresh', action: () => void saveStyle(true) },
					...(entry ? [{ label: tr.common.delete, icon: 'trash', danger: true, action: () => void loadNotes().then(() => (confirmDelete = true)) }] : [])
				]}
			/>
		{/if}
	{/snippet}
</PageHeader>

{#if conflict}
	<div class="banner" role="alert">
		{#if conflict === 'changed'}
			<span>{tr.sketch.thisSketchWasChangedElsewhere}</span>
			<button type="button" class="btn out" onclick={() => void reload()}>{tr.sketch.loadNewVersion}</button>
			<button type="button" class="btn pri" onclick={() => void saveAsNew(true)}>{tr.sketch.saveMineAsACopy}</button>
		{:else}
			<span>{tr.sketch.thisSketchWasDeletedElsewhere}</span>
			<button type="button" class="btn out" onclick={() => void discard()}>{tr.common.discard}</button>
			<button type="button" class="btn pri" onclick={() => void saveAsNew(false)}>{tr.sketch.keepSketch}</button>
		{/if}
	</div>
{/if}

{#if missing}
	<div class="page">
		<div class="gone">
			<h1>{tr.sketch.sketchNotFound}</h1>
			<p class="s">{tr.common.itWasDeletedOrThe}</p>
			<a class="btn out" href="/m/sketch">{tr.sketch.goToSketches}</a>
		</div>
	</div>
{:else}
	<div class="work">
		<div class="canvas" inert={restoring} {@attach mount}></div>
		{#if versionsOpen}
			<Versions
				id={entry?.id ?? null}
				revision={entry?.revision ?? 0}
				disabled={Boolean(conflict) || restoring}
				onrestore={(version: number) => void restore(version)}
				onclose={() => (versionsOpen = false)}
			/>
		{/if}
	</div>
{/if}

<!-- Keys pressed in the dialog are not for the canvas behind it. -->
<!-- svelte-ignore a11y_no_static_element_interactions -->
<div onkeydown={(event) => event.stopPropagation()}>
	<Dialog bind:open={confirmDelete} title={tr.sketch.deleteSketch}>
		{@const name = title.trim() || tr.common.untitled}
		<p class="s">
			{tr.sketch.andAllItsEarlierVersions(name)}
		</p>
		{#if notes.length}
			<p class="s used">{tr.sketch.in} {notes.length === 1 ? tr.sketch.thisNote : tr.sketch.theseNotes} {tr.sketch.itThenSaysSketchDeleted}</p>
			<ul class="s">
				{#each notes as note (note.id)}<li>{note.title}</li>{/each}
			</ul>
		{/if}
		{#snippet actions()}
			<button type="button" class="btn out" onclick={() => (confirmDelete = false)}>{tr.common.cancel}</button>
			<button type="button" class="btn danger" onclick={() => void remove()}>{tr.common.delete}</button>
		{/snippet}
	</Dialog>
</div>

<style>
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
	.used {
		margin-top: 12px;
	}
	ul {
		max-height: 30vh;
		overflow: auto;
		padding-left: 18px;
	}
	.title,
	.customer {
		field-sizing: content;
		height: 28px;
		padding: 0 6px;
		border: 1px solid transparent;
		border-radius: 6px;
		background: none;
		outline: 0;
		text-overflow: ellipsis;
	}
	.title {
		min-width: 120px;
		max-width: 42ch;
		color: var(--ink);
		font-weight: 500;
	}
	.customer {
		min-width: 64px;
		max-width: 24ch;
		font-weight: 400;
	}
	.title:hover,
	.customer:hover {
		border-color: var(--line-strong);
	}
	.title:focus,
	.customer:focus {
		border-color: var(--accent);
		background: var(--field);
	}
	.title::placeholder,
	.customer::placeholder {
		color: var(--soft);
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
	.canvas {
		flex: 1;
		min-width: 0;
	}
	.gone {
		max-width: 520px;
		margin: 80px auto;
		display: flex;
		flex-direction: column;
		align-items: flex-start;
		gap: 12px;
	}
	.canvas :global(.excalidraw) {
		--ui-font: var(--font);
		--color-primary: var(--accent);
		--color-primary-darker: var(--accent);
		--color-surface-primary-container: color-mix(in srgb, var(--accent) 20%, var(--surface));
		--color-on-primary-container: var(--ink);
		--island-bg-color: var(--surface);
		--color-surface-lowest: var(--surface);
		--color-surface-low: var(--surface-2);
		--color-surface-high: var(--surface-2);
	}
	/* Parts that would need the internet or that netdeck does not have: online libraries,
	   publishing, help pages on the web, embedded web pages and Mermaid. */
	.canvas :global(:is(
		.library-menu-browse-button,
		[data-testid='lib-dropdown--remove'],
		.HelpDialog__header,
		[data-testid='toolbar-embeddable'],
		.App-toolbar__extra-tools-dropdown div[style*='font-weight']
	)) {
		display: none;
	}
	@media (max-width: 1000px) {
		.wide,
		.state:not(.dirty) {
			display: none;
		}
	}
</style>
