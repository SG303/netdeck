<script lang="ts">
	// Tasks view (issue #25, decision 26): the tasks of the selection on the left,
	// the selection panel on the right like the other details panels. Embedded in
	// the dashboard's right column it shows the overview or "Alle" with the filters,
	// without the panel.
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { onMount, tick, untrack, type Snippet } from 'svelte';
	import { goto, snapshot } from '$app/navigation';
	import { page } from '$app/state';
	import { api, ApiError } from '#lib/api.ts';
	import Icon from '#lib/components/Icon.svelte';
	import Menu from '#lib/components/Menu.svelte';
	import { onReconnect, subscribe } from '#lib/events.svelte.ts';
	import { toast } from '#lib/toast.svelte.ts';
	import { saveUi, ui } from '#lib/ui.svelte.ts';
	import { Arrangement, customerName, entryTitle, phaseName, rowKey, type Filters, type Group, type Item, type Phase, type Target } from './board';
	import { onMidnight, type Recent } from './dashboard';
	import { copyText, dayLabel, isoDay, relatedLabel } from './format';
	import { CLIENT, KIND, KINDS, type Board, type DeskSettings, type Entry } from './model';
	import Pick from './Pick.svelte';
	import TaskMenu from './TaskMenu.svelte';
	import TaskRow from './TaskRow.svelte';
	import TaskSections from './TaskSections.svelte';

	let {
		embedded = false,
		overview = false,
		recent = [],
		tabs,
		settle,
		adopt,
		openDaily
	}: {
		embedded?: boolean;
		/** Shows only what matters today, by section, instead of the filtered list. */
		overview?: boolean;
		recent?: Recent[];
		/** The dashboard's switch between the two, above the list. */
		tabs?: Snippet;
		/** Saves the daily note open next to the list; false stops the change. */
		settle?: (date: string | null) => Promise<boolean>;
		/** Hands a changed daily note to its editor, null when it is gone. */
		adopt?: (date: string | null, stored: Entry | null) => void;
		openDaily?: (date: string, line: number) => void;
	} = $props();

	const FOLDED = 'netdeck.desk.tasks.folded';

	let board = $state.raw<Board | null>(null);
	let types = $state<string[]>([]);
	let closed = $state(false);
	let filters = $state<Omit<Filters, 'planned'>>({ customer: '', type: '', kind: '', focus: false, done: false });
	let list = $state<HTMLElement>();
	let adding = $state('');
	let draft = $state('');
	let folded = $state<string[]>(readFolded());

	// The selection lives in the address, so "Zurück zu Tasks" restores it.
	const selection = $derived(embedded ? 'all' : (page.url.searchParams.get('sel') ?? 'all'));
	const view = $derived(
		board
			? new Arrangement(
					board,
					overview
						? { customer: '', type: '', kind: '', focus: false, done: true, planned: true }
						: { ...filters, planned: ui.deskPlanned }
				)
			: null
	);
	/** Planned tasks of the selection that are not shown; the list says so instead of dropping them. */
	const hidden = $derived(
		ui.deskPlanned || !view
			? []
			: view.dated.filter(
					({ row, host, task }) =>
						row.group === 'planned' &&
						(!selectedEntry || [host.id, host.in_project, task?.in_project].includes(selectedEntry.id))
				)
	);
	let menu = $state.raw<{ item: Item; x: number; y: number } | null>(null);

	/** The task whose text is being edited in its row. */
	let editing = $state.raw<Item | null>(null);

	function showPlanned() {
		ui.deskPlanned = !ui.deskPlanned;
		saveUi();
	}

	function readFolded(): string[] {
		try {
			return JSON.parse(localStorage.getItem(FOLDED) ?? '[]') as string[];
		} catch {
			return [];
		}
	}

	function fold(ids: string[]) {
		folded = ids;
		try {
			localStorage.setItem(FOLDED, JSON.stringify(ids));
		} catch {
			// storage unavailable: folding lasts for this visit
		}
	}

	let sequence = 0;
	async function load() {
		// Covers the reload that this tab's own change event has scheduled.
		clearTimeout(timer);
		const mine = ++sequence;
		try {
			const loaded = await api.get<Board>(`/api/m/desk/tasks?closed=${closed}`);
			if (mine !== sequence) return;
			board = loaded;
			await returnTo();
		} catch (e) {
			if (mine === sequence) toast(e instanceof ApiError ? e.message : tr.desk.loadingFailed);
		}
	}

	// The way back shows the list as it was left: filters, position and the opened task.
	let opened = '';
	let position: { scroll: number; opened: string } | null = null;
	snapshot({
		id: untrack(() => (embedded ? 'desk.dashboard.tasks' : 'desk.tasks')),
		capture: () => ({ filters: $state.snapshot(filters), closed, scroll: list?.scrollTop ?? 0, opened }),
		restore(left) {
			filters = left.filters;
			closed = left.closed;
			position = { scroll: left.scroll, opened: left.opened };
			void load();
		}
	});

	async function returnTo() {
		if (!position || !list) return;
		const { scroll, opened: key } = position;
		position = null;
		await tick();
		list.scrollTop = scroll;
		if (key) list.querySelector<HTMLElement>(`[data-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
	}

	function select(key: string) {
		const url = new URL(page.url.href);
		url.searchParams.set('sel', key);
		void goto(url, { replace: true, reset: false });
		adding = '';
	}

	let timer: ReturnType<typeof setTimeout> | undefined;
	onMount(() => {
		void api.get<DeskSettings>('/api/m/desk/settings').then((s) => (types = s.types));
		void load();
		const off = subscribe(['desk.changed'], () => {
			clearTimeout(timer);
			timer = setTimeout(() => void load(), 120);
		});
		const offReconnect = onReconnect(() => void load());
		// Planned tasks become due with the new day.
		const offMidnight = onMidnight(() => void load());
		return () => {
			clearTimeout(timer);
			offMidnight();
			off();
			offReconnect();
		};
	});

	/** A note after a change, null when it is gone; `date` names a daily note. */
	type Changed = { date: string | null; entry: Entry | null };

	/** Saves the open daily note if it is one of `dates`, sends the change and hands the
	 *  stored notes back to its editor. */
	async function act<T>(dates: (string | null)[], request: () => Promise<T>, changed: (done: T) => Changed[]): Promise<T | null> {
		for (const date of dates) if (settle && !(await settle(date))) return null;
		let done: T | null = null;
		try {
			done = await request();
			for (const { date, entry } of changed(done)) adopt?.(date, entry);
		} catch (e) {
			toast(e instanceof ApiError ? e.message : tr.common.failed);
		}
		await load();
		return done;
	}

	type LineChange =
		| { op: 'toggle' | 'star' }
		| { op: 'date'; date: string | null }
		| { op: 'text'; text: string }
		| { op: 'line'; text: string; since: string };
	type NoteChange = {
		done?: boolean;
		starred?: boolean;
		status?: 'open' | 'waiting';
		follow_up?: string | null;
		title?: string;
	};

	const entryUrl = (id: string) => `/api/m/desk/entries/${id}`;

	/** Changes a checkbox line or a task note. With a message, a toast offers the way back. */
	async function change(item: Item, line: LineChange, note: NoteChange, message = '', back?: [LineChange, NoteChange]) {
		const { task, row } = item;
		const stored =
			row.kind === 'line'
				? await act(
						[item.host.date],
						() =>
							api.post<Entry>(`${entryUrl(item.host.id)}/lines`, {
								line: row.line,
								expected: row.raw,
								...line,
								client: CLIENT
							}),
						(entry) => [{ date: item.host.date, entry }]
					)
				: await act(
						[],
						() =>
							api.patch<Entry>(`${entryUrl(row.task)}/task`, {
								revision: task!.revision,
								...note,
								client: CLIENT
							}),
						() => []
					);
		if (!stored || !message) return;
		if (!back) return toast(message);
		const changed: Item =
			row.kind === 'line'
				? { ...item, row: { ...row, raw: stored.body.split('\n')[row.line] } }
				: { ...item, task: { ...task!, revision: stored.revision } };
		undoable(message, () => change(changed, ...back));
	}

	function undoable(message: string, undo: () => Promise<unknown>) {
		toast(message, { label: tr.desk.undo, action: () => void undo() });
	}

	/** The status and date a task note had, to restore them. */
	function noteBefore(item: Item): NoteChange {
		if (item.done) return { done: true };
		return { status: item.task?.status === 'waiting' ? 'waiting' : 'open', follow_up: item.row.date };
	}

	function toggle(item: Item) {
		const op: LineChange = { op: 'toggle' };
		void change(item, op, { done: !item.done }, item.done ? tr.desk.openAgain : tr.common.done, [op, noteBefore(item)]);
	}

	function star(item: Item) {
		void change(item, { op: 'star' }, { starred: !item.starred });
	}

	function setDate(item: Item, day: string | null) {
		const message = !day
			? tr.desk.dateRemoved
			: day <= isoDay(new Date())
				? tr.desk.dueToday
				: item.starred
					? tr.desk.dueOnStaysInFocus(dayLabel(day))
					: tr.desk.appearsAgainOn(dayLabel(day));
		void change(item, { op: 'date', date: day }, { status: day ? 'waiting' : 'open', follow_up: day }, message, [
			{ op: 'date', date: item.row.date },
			noteBefore(item)
		]);
	}

	function rename(item: Item, text: string) {
		editing = null;
		const { row } = item;
		if (!text.trim() || text.trim() === item.text) return;
		const back: LineChange =
			row.kind === 'line' ? { op: 'line', text: row.raw, since: row.since } : { op: 'text', text: item.text };
		void change(item, { op: 'text', text }, { title: text }, tr.desk.textChanged, [back, { title: item.text }]);
	}

	/** Sends the line of an item to one of its note's actions. */
	function send<T>(item: Item, action: string, more = {}): Promise<T> {
		const { row, host } = item;
		return api.post<T>(`${entryUrl(host.id)}/${action}`, {
			line: row.line,
			expected: row.kind === 'line' ? row.raw : '',
			...more,
			client: CLIENT
		});
	}

	async function promote(item: Item) {
		const { date } = item.host;
		const done = await act(
			[date],
			() => send<{ task: Entry; note: Entry }>(item, 'promote'),
			({ note }) => [{ date, entry: note }]
		);
		if (done) toast(tr.desk.taskNoteCreated, { label: tr.desk.open, href: `/m/desk/note/${done.task.id}` });
	}

	type Undo = { line: number; before: string | null; block: string; since: Record<string, string> };
	type Moved = { entry: string; line: number; block: string };

	/** Puts a removed or moved task back with its nested lines and its age. */
	function restore(item: Item, undo: Undo, moved?: Moved, targetDate: string | null = null) {
		const { id, date } = item.host;
		return act(
			moved ? [date, targetDate] : [date],
			() =>
				api.post<{ entry: Entry; target: Entry | null }>(`${entryUrl(id)}/restore`, {
					day: date,
					undo,
					moved,
					client: CLIENT
				}),
			({ entry, target }) => [{ date, entry }, ...(moved ? [{ date: targetDate, entry: target }] : [])]
		);
	}

	/** Says how many nested lines went along. */
	function nested(undo: Undo): string {
		const count = undo.block.split('\n').filter((line) => line.trim()).length - 1;
		return count ? tr.desk.with(count, count === 1 ? tr.desk.nestedLine : tr.desk.nestedLines) : '';
	}

	async function move(item: Item, target: Target) {
		const { date } = item.host;
		const done = await act(
			[date, target.day],
			() =>
				send<{ entry: Entry | null; target: Entry; undo: Undo; moved: Moved }>(item, 'move', {
					target: target.id,
					day: target.day
				}),
			(d) => [
				{ date, entry: d.entry },
				{ date: d.target.date, entry: d.target }
			]
		);
		if (!done) return;
		undoable(tr.desk.movedTo(target.title, nested(done.undo)), () =>
			restore(item, done.undo, done.moved, done.target.date)
		);
	}

	async function remove(item: Item) {
		const { date } = item.host;
		if (item.task && item.row.kind === 'task') {
			const { id, revision } = item.task;
			const done = await act(
				[],
				() => api.del(`${entryUrl(id)}?revision=${revision}&client=${CLIENT}`).then(() => true),
				() => []
			);
			if (done) toast(tr.desk.taskNoteDeleted);
			return;
		}
		const done = await act(
			[date],
			() => send<{ entry: Entry | null; undo: Undo }>(item, 'remove'),
			({ entry }) => [{ date, entry }]
		);
		if (done) undoable(tr.desk.deleted(nested(done.undo)), () => restore(item, done.undo));
	}

	function open(item: Item) {
		opened = rowKey(item);
		if (openDaily && !item.task && item.host.date) {
			openDaily(item.host.date, item.row.line);
			return;
		}
		if (!item.task && item.host.date) {
			void goto(`/m/desk?day=${item.host.date}&line=${item.row.line}&from=tasks`);
			return;
		}
		const target =
			item.task && item.row.kind === 'task'
				? `/m/desk/note/${item.task.id}?from=tasks`
				: `/m/desk/note/${item.host.id}?line=${item.row.line}&from=tasks`;
		void goto(target);
	}

	async function writeClipboard(text: string) {
		try {
			await navigator.clipboard.writeText(text);
			toast(tr.desk.copied);
		} catch {
			toast(tr.common.copyingIsNotPossible);
		}
	}

	async function copyItem(item: Item) {
		if (item.task) {
			const task = await api.get<Entry>(`/api/m/desk/entries/${item.task.id}`);
			await writeClipboard(copyText(task.title, task.customer, task.ticket, task.body));
		} else {
			await writeClipboard(copyText(item.text, item.host.customer, item.host.ticket));
		}
	}

	async function copyEntry(id: string) {
		const entry = await api.get<Entry>(`/api/m/desk/entries/${id}`);
		await writeClipboard(copyText(entry.title || entryTitle(entry as never), entry.customer, entry.ticket, entry.body));
	}

	async function addTask(entryId: string, phase: Phase) {
		const text = draft.trim();
		if (!text) return;
		try {
			await api.post(`/api/m/desk/entries/${entryId}/add`, {
				heading: phase.heading,
				expected: phase.raw,
				text,
				client: CLIENT
			});
			draft = '';
		} catch (e) {
			toast(e instanceof ApiError ? e.message : tr.common.failed);
		}
		await load();
	}

	// ↑/↓ moves through the panel (outside of inputs).
	const keys = $derived(
		view
			? [
					'all',
					'focus',
					'follow',
					'projects',
					...view.panel().flatMap((c) => c.entries.map((e) => `entry:${e.entry.id}`))
				]
			: []
	);
	function onKey(event: KeyboardEvent) {
		if (embedded) return;
		const target = event.target as HTMLElement;
		if (target.closest('input, textarea, select, [contenteditable]') || event.altKey || event.ctrlKey) return;
		if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
		const at = keys.indexOf(selection);
		const next = keys[Math.min(keys.length - 1, Math.max(0, at + (event.key === 'ArrowDown' ? 1 : -1)))];
		if (next && next !== selection) {
			event.preventDefault();
			select(next);
		}
	}

	const selectedEntry = $derived(
		selection.startsWith('entry:') ? (view?.entries.get(selection.slice(6)) ?? null) : null
	);
	const heading = $derived.by(() => {
		if (selectedEntry) return [selectedEntry.customer, entryTitle(selectedEntry)].filter(Boolean).join(' · ');
		return { all: tr.common.all, focus: tr.desk.focus, follow: tr.desk.withDate, projects: tr.desk.projects }[selection] ?? tr.common.all;
	});
	const rowProps = $derived({
		active: menu?.item ?? null,
		editing,
		onrename: rename,
		oncancel: () => (editing = null),
		ontoggle: toggle,
		onstar: star,
		onopen: open,
		onmenu: (item: Item, x: number, y: number) => (menu = { item, x, y })
	});
</script>

<svelte:window onkeydown={onKey} />

{#snippet show()}
	<Menu
		title={tr.common.show}
		icon="settings"
		items={[
			{ label: tr.desk.plannedTasks, icon: 'check', checked: ui.deskPlanned, action: showPlanned },
			{ label: tr.desk.doneTasks, icon: 'check', checked: filters.done, action: () => (filters.done = !filters.done) },
			overview
				? {
						label: tr.desk.recentlyEdited,
						icon: 'check',
						checked: ui.deskRecent,
						action: () => {
							ui.deskRecent = !ui.deskRecent;
							saveUi();
						}
					}
				: {
						label: tr.desk.closedNotes,
						icon: 'check',
						checked: closed,
						action: () => {
							closed = !closed;
							void load();
						}
					}
		]}
	/>
{/snippet}

{#snippet taskRows(item: Item, compact: boolean, context: boolean)}
	<TaskRow {item} {compact} {context} linkedProject={compact ? view?.linkedProject(item) : undefined} {...rowProps} />
	{#each item.children as child (child.row.entry + ':' + child.row.line)}
		<TaskRow item={child} {compact} nested {...rowProps} />
	{/each}
{/snippet}

{#snippet phases(group: Group, withAdd: boolean)}
	{#each group.phases as phase (phase.heading)}
		{#if phase.items.length || withAdd}
			{#if withAdd || phase.heading !== -1}
				<div class="phase">
					<span>{phaseName(phase.name)}</span>
					<span class="q">{view?.count(phase.items)}</span>
				</div>
			{/if}
			{#each phase.items as item (item.row.entry + ':' + item.row.line + ':' + (item.task?.id ?? ''))}
				{@render taskRows(item, !withAdd, false)}
			{/each}
			{#if withAdd}
				{@const key = `${group.entry.id}:${phase.heading}`}
				{#if adding === key}
					<form
						class="add"
						onsubmit={(e) => {
							e.preventDefault();
							void addTask(group.entry.id, phase);
						}}
					>
						<Icon name="plus" />
						<!-- svelte-ignore a11y_autofocus -->
						<input
							bind:value={draft}
							placeholder={tr.desk.newTaskIn(phaseName(phase.name))}
							aria-label={tr.desk.newTaskIn2(phaseName(phase.name))}
							maxlength="2000"
							autofocus
							onkeydown={(e) => e.key === 'Escape' && ((adding = ''), (draft = ''))}
						/>
						<span class="hint">{tr.desk.inTheNoteAtThe} <code>- [ ] Text</code></span>
						<span class="kbd">Enter</span><span class="kbd">Esc</span>
					</form>
				{:else}
					<button
						type="button"
						class="plus"
						aria-label={tr.desk.addATaskTo(phaseName(phase.name))}
						onclick={() => ((adding = key), (draft = ''))}
					>
						<Icon name="plus" />{tr.desk.task}
					</button>
				{/if}
			{/if}
		{/if}
	{/each}
{/snippet}

{#snippet linked(projectId: string)}
	{@const items = view?.linked(projectId) ?? []}
	{#if items.length}
		<div class="phase"><span>{tr.desk.inOtherNotes}</span><span class="q">{view?.count(items)}</span></div>
		{#each items as item (rowKey(item))}
			{@render taskRows(item, false, true)}
		{/each}
	{/if}
{/snippet}

{#snippet groupHeader(group: Group, member = false)}
	<div class="ghead" class:member>
		{#if member}<Icon name={group.entry.kind === 'task' ? 'check' : 'note'} />{/if}
		{#if group.entry.customer && !member}<span class="tag">{group.entry.customer}</span>{/if}
		<b>{entryTitle(group.entry)}</b>
		{#if member}<span class="q">{KIND[group.entry.kind]}</span>{/if}
		{#if group.entry.ticket && !member}<span class="q">{group.entry.ticket}</span>{/if}
		{#if !member && view?.board.progress[group.entry.id]}
			{@const p = view.board.progress[group.entry.id]}
			<span class="total">{p.total ? tr.desk.plan(p.done, p.total) : ''}</span>
			{#if p.related}<span class="related">{relatedLabel(p.related)}</span>{/if}
		{/if}
		<span class="actions">
			{#if !member}
				<button type="button" class="btn out" onclick={() => void copyEntry(group.entry.id)}>
					<Icon name="copy" />{tr.desk.copyNote}
				</button>
			{/if}
			<a class="btn" href={group.entry.date ? `/m/desk?day=${group.entry.date}&from=tasks` : `/m/desk/note/${group.entry.id}?from=tasks`}><Icon name="external" />{tr.desk.goToNote}</a>
		</span>
	</div>
{/snippet}

{#if tabs}
	<div class="views">{@render tabs()}<span class="spacer"></span>{@render show()}</div>
{/if}
<div class="frame">
<div class="layout">
	<div class="main" class:embedded bind:this={list}>
		{#if !embedded}
			<header class="top">
				<h1>{tr.desk.tasks}</h1>
				{#if view}<span class="count">{tr.desk.openOrWaiting(view.open)}</span>{/if}
				<span class="spacer"></span>
				{#if !ui.detailsOpen}
					<button
						type="button"
						class="btn out"
						onclick={() => {
							ui.detailsOpen = true;
							saveUi();
						}}><Icon name="panel-right" />{tr.desk.selection} <span class="kbd">Ctrl+Alt+B</span></button
					>
				{/if}
				{#if selection === 'projects' && view}
					{@const all = view.projects().map((p) => p.id)}
					<button
						type="button"
						class="btn out"
						onclick={() => fold(all.every((id) => folded.includes(id)) ? [] : all)}
					>
						{all.every((id) => folded.includes(id)) ? tr.desk.expandAll : tr.desk.collapseAll}
					</button>
				{/if}
			</header>
		{/if}
		{#if !overview}
		<div class="filters">
			<div class="picks">
				<Pick label={tr.common.customer} all={tr.common.allCustomers} options={(view?.customers ?? []).map((name) => ({ value: name, label: customerName(name) }))} bind:value={filters.customer} />
				<Pick label={tr.common.type} all={tr.desk.allTypes} options={types.map((name) => ({ value: name, label: name }))} bind:value={filters.type} />
				<Pick label={tr.desk.kind} all={tr.desk.allKinds} options={KINDS} bind:value={filters.kind} />
			</div>
			<button
				type="button"
				class="only"
				aria-label={tr.desk.focusOnly}
				aria-pressed={filters.focus}
				title={tr.desk.focusOnly}
				onclick={() => (filters.focus = !filters.focus)}><Icon name="star" /><span>{tr.desk.focus}</span></button
			>
			{#if !tabs}{@render show()}{/if}
		</div>

		{/if}
		{#if !embedded && !ui.detailsOpen}<p class="shown">{heading}</p>{/if}

		{#if view}
			<div class="body" class:overview>
				{#if overview}
					<TaskSections
						{view}
						planned={ui.deskPlanned}
						done={filters.done}
						recent={ui.deskRecent ? recent : null}
						{...rowProps}
					/>
				{:else if selectedEntry}
					{@const group = view.group(selectedEntry)}
					{@render groupHeader(group)}
					{@render phases(group, true)}
					{#each group.members as member (member.entry.id)}
						{@render groupHeader(member, true)}
						{@render phases(member, true)}
					{/each}
					{@render linked(selectedEntry.id)}
				{:else if selection === 'projects' || selection === 'all'}
					{@const compact = selection === 'all'}
					{#if compact}
						{#each view.standalone() as item (item.row.entry + ':' + item.row.line)}
							{@render taskRows(item, true, true)}
						{/each}
					{/if}
					{#each view.projects() as project (project.id)}
						{@const group = view.group(project)}
						{@const progress = view.board.progress[project.id]}
						{@const isFolded = folded.includes(project.id)}
						<section class="project" class:compact aria-label={entryTitle(project)}>
							<div class="phead">
								<button
									type="button"
									class="btn sq"
									aria-expanded={!isFolded}
									aria-label="{project.title} {isFolded ? tr.desk.expand : tr.desk.collapse}"
									onclick={() =>
										fold(isFolded ? folded.filter((id) => id !== project.id) : [...folded, project.id])}
									><Icon name={isFolded ? 'chevron-right' : 'chevron-down'} /></button
								>
								{#if compact}
									<Icon name="folder" />
									<a href="/m/desk/note/{project.id}?from=tasks">{entryTitle(project)}</a>
									{#if project.customer}<span class="q">{project.customer}</span>{/if}
									<span class="q">{tr.desk.open2(view.projectOpen(group))}</span>
								{:else}
									{@render groupHeader(group)}
								{/if}
							</div>
							{#if !compact && progress?.phases.length}
								<div class="bars">
									{#each progress.phases as phase (phase.name)}
										<div class="bar">
											<span class="name">{phaseName(phase.name)}</span>
											<span class="num">{phase.done} / {phase.total}</span>
											<span class="track"
												><span class="fill" class:full={phase.done === phase.total} style:width="{(phase.done / phase.total) * 100}%"
												></span></span
											>
										</div>
									{/each}
								</div>
							{/if}
							{#if !isFolded}
								{@render phases(group, !compact)}
								{#if compact && group.members.length && group.phases.some((p) => p.heading !== -1 && p.items.length)}
									<div class="phase">{tr.desk.otherTasks}</div>
								{/if}
								{#each group.members as member (member.entry.id)}
									{#if compact}
										{#each member.phases as phase (phase.heading)}
											{#each phase.items as item (item.row.line)}
												{@render taskRows(item, true, true)}
											{/each}
										{/each}
									{:else}
										{@render groupHeader(member, true)}
										{@render phases(member, true)}
									{/if}
								{/each}
								{#if !compact}{@render linked(project.id)}{/if}
							{/if}
						</section>
					{:else}
						{#if !compact}
							<p class="empty">{tr.desk.noActiveProjectsWithOpen}</p>
						{:else if !view.items.length}
							<p class="empty">{tr.desk.noOpenTasksWriteIn} <code>- [ ] Text</code> {tr.desk.orPressAltT}</p>
						{/if}
					{/each}
				{:else if selection === 'focus' || selection === 'follow'}
					{@const items = selection === 'focus' ? view.focus() : view.dated}
					{#each items as item (item.row.entry + ':' + item.row.line + ':' + (item.task?.id ?? ''))}
						<TaskRow {item} context {...rowProps} />
					{:else}
						<p class="empty">
							{selection === 'focus'
								? tr.desk.nothingInFocusMarkImportant
								: tr.desk.noTasksWithADate}
						</p>
					{/each}
				{/if}
				{#if hidden.length && selection !== 'focus' && selection !== 'follow'}
					<button type="button" class="planned" onclick={showPlanned}>
						<Icon name="clock" />{hidden.length}
						{hidden.length === 1 ? tr.desk.plannedTask : tr.desk.plannedTasksLower} {tr.desk.hiddenNextOneOn(dayLabel(hidden[0].row.date!))}
					</button>
				{/if}
			</div>
		{/if}
	</div>

	{#if !embedded && ui.detailsOpen && view}
		<aside class="panel" aria-label={tr.desk.selection}>
			<div class="phd">
				<h2>{tr.desk.selection}</h2>
				<button
					type="button"
					class="btn sq"
					aria-label={tr.desk.closeSelection}
					onclick={() => {
						ui.detailsOpen = false;
						saveUi();
					}}><Icon name="x" /></button
				>
			</div>
			<nav class="sel">
				{#each [{ key: 'all', label: tr.common.all, icon: 'clipboard', n: view.open }, { key: 'focus', label: tr.desk.focus, icon: 'star', n: view.focus().length }, { key: 'follow', label: tr.desk.withDate, icon: 'clock', n: view.dated.length }, { key: 'projects', label: tr.desk.projects, icon: 'folder', n: view.projects().length }] as s (s.key)}
					<button type="button" class:on={selection === s.key} aria-current={selection === s.key} onclick={() => select(s.key)}>
						<Icon name={s.icon} /><span class="label">{s.label}</span><span class="n">{s.n}</span>
					</button>
				{/each}
				{#each view.panel() as c (c.customer)}
					<div class="cust"><span>{customerName(c.customer)}</span><span class="n">{c.open}</span></div>
					{#each c.entries as e (e.entry.id)}
						<button
							type="button"
							class:on={selection === `entry:${e.entry.id}`}
							class:member={e.member}
							aria-current={selection === `entry:${e.entry.id}`}
							onclick={() => select(`entry:${e.entry.id}`)}
						>
							<Icon name={e.entry.kind === 'task' ? 'check' : e.entry.project ? 'folder' : 'note'} />
							<span class="label">{entryTitle(e.entry)}</span><span class="n">{e.open}</span>
						</button>
					{/each}
				{/each}
			</nav>
			<p class="keys"><span class="kbd">↑</span><span class="kbd">↓</span> {tr.desk.changeSelection}</p>
		</aside>
	{/if}
</div>
</div>

{#if menu}
	{#key menu}
		<TaskMenu
			{...menu}
			onclose={() => (menu = null)}
			ontoggle={toggle}
			onstar={star}
			ondate={setDate}
			oncopy={copyItem}
			onopen={open}
			onpromote={promote}
			targets={() => view?.targets(menu!.item) ?? []}
			onedit={(item: Item) => (editing = item)}
			onmove={move}
			onremove={remove}
		/>
	{/key}
{/if}

<style>
	.views {
		display: flex;
		flex: none;
		gap: 4px;
		padding: 8px 14px;
		border-bottom: 1px solid var(--line);
	}
	.frame {
		flex: 1;
		min-height: 0;
		container: task-layout / inline-size;
	}
	.layout {
		height: 100%;
		display: flex;
	}
	/* TaskRow, the filters and the headings adapt to the width left for the list. */
	.main {
		flex: 1;
		min-width: 0;
		overflow: auto;
		padding: 26px 28px 80px;
		container: tasks / inline-size;
	}
	/* The rows' own 6px inset lines the text up with the tabs above. */
	.main.embedded {
		padding: 0 18px 40px;
	}
	.top {
		display: flex;
		flex-wrap: wrap;
		align-items: baseline;
		gap: 6px 10px;
	}
	.count {
		color: var(--soft);
		white-space: nowrap;
	}
	.filters {
		display: flex;
		align-items: flex-start;
		gap: 4px;
		margin: 14px 0 8px;
	}
	.picks {
		flex: 1;
		min-width: 0;
		display: flex;
		flex-wrap: wrap;
		gap: 4px;
	}
	.embedded .filters {
		margin-top: 8px;
	}
	.filters :global(.btn.sq) {
		width: 24px;
		height: 24px;
	}
	.only {
		display: inline-flex;
		align-items: center;
		gap: 4px;
		height: 24px;
		padding: 0 6px;
		border-radius: 6px;
		color: var(--soft);
		font-size: 12px;
	}
	.only:hover {
		background: var(--hover);
		color: var(--ink);
	}
	.only :global(.i) {
		width: 13px;
		height: 13px;
	}
	.only[aria-pressed='true'] {
		background: color-mix(in srgb, var(--warn) 12%, transparent);
		color: var(--warn);
	}
	.only[aria-pressed='true'] :global(.i) {
		fill: currentColor;
	}
	@container tasks (max-width: 300px) {
		.only span {
			display: none;
		}
	}
	.shown {
		color: var(--soft);
		font-weight: 500;
		margin-top: 10px;
	}
	.body {
		margin-top: 8px;
		border-top: 1px solid var(--line);
	}
	.body.overview {
		margin-top: 0;
		border: 0;
	}
	.planned {
		display: flex;
		align-items: center;
		gap: 8px;
		width: 100%;
		padding: 12px 6px;
		color: var(--soft);
		font-size: 12.5px;
		text-align: left;
	}
	.overview .planned {
		border-top: 1px solid var(--line);
	}
	.planned:hover {
		color: var(--accent);
	}
	.ghead {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 6px 10px;
		padding: 18px 6px 8px;
	}
	.actions {
		display: flex;
		gap: 10px;
		margin-left: auto;
	}
	.ghead b {
		font-size: 16px;
		font-weight: 600;
	}
	.ghead.member b {
		font-size: 13.5px;
	}
	.ghead.member {
		padding-top: 14px;
		color: var(--soft);
	}
	.tag {
		font-size: 11px;
		font-weight: 600;
		color: var(--soft);
		border: 1px solid var(--line-strong);
		border-radius: 4px;
		padding: 1px 5px;
	}
	.total {
		font-weight: 600;
		margin-left: 4px;
	}
	.related {
		color: var(--warn);
		font-size: 12.5px;
	}
	.phase {
		display: flex;
		align-items: center;
		gap: 8px;
		padding: 12px 6px 6px;
		color: var(--soft);
		font-weight: 600;
		font-size: 12.5px;
	}
	.phase::after {
		content: '';
		flex: 1;
		height: 1px;
		background: var(--line);
	}
	.plus {
		display: flex;
		align-items: center;
		gap: 8px;
		width: 100%;
		padding: 8px 6px;
		color: var(--soft);
	}
	.plus:hover {
		color: var(--ink);
	}
	.add {
		display: flex;
		align-items: center;
		gap: 10px;
		padding: 6px 10px;
		margin: 4px 0;
		border: 1px solid var(--accent);
		border-radius: 6px;
		color: var(--soft);
	}
	.add input {
		flex: 1;
		min-width: 0;
		border: 0;
		outline: 0;
		background: none;
		font-size: 13.5px;
		color: var(--ink);
	}
	.add .hint {
		white-space: nowrap;
	}
	.project {
		border-bottom: 1px solid var(--line);
		padding-bottom: 10px;
	}
	.project.compact {
		margin-top: 16px;
		border-left: 2px solid var(--line-strong);
		padding: 0 0 0 8px;
		border-bottom: 0;
	}
	.compact .phead {
		gap: 8px;
		min-height: 36px;
	}
	.compact .phead a {
		color: var(--ink);
		font-weight: 600;
	}
	.compact .phead a,
	.compact .phead .q {
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.compact .phead .q:last-child {
		flex: none;
	}
	.compact .phead a:hover {
		text-decoration: underline;
	}
	.phead {
		display: flex;
		align-items: center;
	}
	.phead .ghead {
		flex: 1;
	}
	.bars {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
		gap: 10px 24px;
		padding: 0 6px 8px 34px;
	}
	.bar {
		display: grid;
		grid-template-columns: 1fr auto;
		gap: 4px;
		color: var(--soft);
		font-size: 12px;
	}
	.num {
		color: var(--ink);
		font-weight: 500;
	}
	.track {
		grid-column: span 2;
		height: 4px;
		border-radius: 2px;
		background: var(--line-strong);
		overflow: hidden;
	}
	.fill {
		display: block;
		height: 100%;
		background: var(--accent);
	}
	.fill.full {
		background: var(--good);
	}
	.empty {
		color: var(--soft);
		padding: 28px 6px;
	}
	.panel {
		width: 286px;
		flex: none;
		border-left: 1px solid var(--line);
		background: var(--surface);
		display: flex;
		flex-direction: column;
		min-height: 0;
	}
	.phd {
		display: flex;
		align-items: center;
		justify-content: space-between;
		padding: 14px 12px 10px 18px;
		border-bottom: 1px solid var(--line);
	}
	.phd h2 {
		font-size: 14px;
		font-weight: 600;
	}
	.sel {
		flex: 1;
		overflow: auto;
		padding: 8px 10px;
		display: flex;
		flex-direction: column;
		gap: 1px;
	}
	.sel button {
		display: flex;
		align-items: center;
		gap: 10px;
		padding: 6px 8px;
		border-radius: 6px;
		color: var(--soft);
		text-align: left;
	}
	.sel button:hover {
		background: var(--hover);
		color: var(--ink);
	}
	.sel button.on {
		background: var(--surface-2);
		color: var(--ink);
		font-weight: 600;
		box-shadow: inset 2px 0 0 var(--accent);
	}
	.sel button.member {
		margin-left: 22px;
	}
	.label {
		flex: 1;
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.n {
		color: var(--soft);
		font-size: 12px;
	}
	.cust {
		display: flex;
		justify-content: space-between;
		padding: 14px 8px 4px;
		margin-top: 6px;
		border-top: 1px solid var(--line);
		font-weight: 600;
		font-size: 12.5px;
	}
	.keys {
		padding: 10px 18px;
		border-top: 1px solid var(--line);
		color: var(--soft);
		display: flex;
		align-items: center;
		gap: 6px;
		font-size: 12px;
	}
	code {
		font-size: 12px;
	}
	@container tasks (max-width: 640px) {
		.add .hint {
			display: none;
		}
	}
	/* Next to a narrow list the selection takes less room, then moves above it. */
	@container task-layout (max-width: 720px) {
		.main:not(.embedded) {
			padding: 20px 18px 60px;
		}
		.panel {
			width: 220px;
		}
	}
	@container task-layout (max-width: 520px) {
		.layout {
			flex-direction: column;
		}
		.main:not(.embedded) {
			flex: 1 1 60%;
		}
		.panel {
			order: -1;
			flex: 0 1 40%;
			width: auto;
			border-left: 0;
			border-bottom: 1px solid var(--line);
		}
		.keys {
			display: none;
		}
	}
</style>
