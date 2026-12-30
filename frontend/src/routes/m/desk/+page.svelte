<script lang="ts">
	import { locale, tr } from '#lib/i18n/index.svelte.ts';
	import { onMount, tick } from 'svelte';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import Icon from '#lib/components/Icon.svelte';
	import { toast } from '#lib/toast.svelte.ts';
	import { DESK_RAIL_DEFAULT, saveUi, ui } from '#lib/ui.svelte.ts';
	import DeskHeader from './DeskHeader.svelte';
	import NoteEditor from './NoteEditor.svelte';
	import TaskView from './TaskView.svelte';
	import { phaseName } from './board';
	import { backLabel, goBack, openedFrom } from './back';
	import { watchDashboard, type Dashboard } from './dashboard';
	import { isoDay, relatedLabel } from './format';
	import type { Entry } from './model';
	import { deskKeys } from './shortcuts.svelte';

	let data = $state.raw<Dashboard>();
	let journal = $state<{
		focus(line?: number): void;
		settle(): Promise<boolean>;
		adopt(stored: Entry | null): void;
	}>();
	// Keep the date fixed while typing, even across midnight.
	const day = $derived.by(() => {
		const requested = page.url.searchParams.get('day');
		if (requested && !requested.startsWith('0000') && /^\d{4}-\d\d-\d\d$/.test(requested) && isoDay(new Date(requested + 'T12:00')) === requested) return requested;
		return isoDay(new Date());
	});
	const from = $derived(openedFrom(page.url));
	const date = $derived(new Date(day + 'T12:00'));
	const dailyLink = $derived(page.url.searchParams.has('focus') || page.url.searchParams.has('day'));
	const key = 'netdeck.desk.dashboard.';
	/** Stored names of the sections: the German ones, whatever the language is. */
	const DAILY = 'Tagesnotiz'; // stays German
	const PROJECTS = 'Aktive Projekte'; // stays German
	function expanded(name: string) {
		try {
			return localStorage.getItem(key + name) !== 'closed';
		} catch {
			return true;
		}
	}
	let opened = $state<Record<string, boolean>>({});
	function show(name: string, open: boolean) {
		opened[name] = open;
		try {
			localStorage.setItem(key + name, open ? 'open' : 'closed');
		} catch {
			// Folding still works during this visit.
		}
	}
	function move(offset: number) {
		const next = new Date(date.getFullYear(), date.getMonth(), date.getDate() + offset);
		return `/m/desk?day=${isoDay(next)}`;
	}
	function focus(line?: number) {
		show(DAILY, true);
		void tick().then(() => journal?.focus(line));
	}

	watchDashboard<Dashboard>(false, (snapshot) => (data = snapshot));
	$effect(() => {
		if (dailyLink && day) show(DAILY, true);
	});
	function today() {
		const current = isoDay(new Date());
		if (day === current) focus();
		else void goto(`/m/desk?day=${current}&focus=daily`);
	}

	// The task list on the right changes notes on the server. Save the open daily
	// note first; its editor then takes over the change (adopt).
	async function settle(date: string | null) {
		if (date !== day || !journal || (await journal.settle())) return true;
		toast(tr.desk.theDailyNoteIsNot);
		return false;
	}
	function adopt(date: string | null, stored: Entry | null) {
		if (date === day) journal?.adopt(stored);
	}
	function openDaily(date: string, line: number) {
		if (date === day) focus(line);
		else void goto(`/m/desk?day=${date}&line=${line}`);
	}
	function showTasks(tasks: boolean) {
		ui.deskTasks = tasks;
		saveUi();
	}

	// Drag the line between the columns; both keep a usable width.
	const RAIL_MIN = 280;
	const COLUMN_MIN = 420;
	let split = $state<HTMLElement>();
	let dragging = $state(false);
	function setRail(pixels: number) {
		if (!split) return;
		const total = split.clientWidth;
		const width = Math.max(RAIL_MIN, Math.min(total - COLUMN_MIN, pixels));
		ui.deskRail = Math.round((width / total) * 1000) / 10;
	}
	function dragStart(event: PointerEvent & { currentTarget: HTMLElement }) {
		if (event.button !== 0) return;
		event.preventDefault();
		event.currentTarget.setPointerCapture(event.pointerId);
		dragging = true;
	}
	function dragMove(event: PointerEvent) {
		if (dragging && split) setRail(split.getBoundingClientRect().right - event.clientX);
	}
	function dragEnd() {
		if (!dragging) return;
		dragging = false;
		saveUi();
	}
	function resizeKey(event: KeyboardEvent) {
		const step = { ArrowLeft: 24, ArrowRight: -24 }[event.key];
		if (!step || !split || event.altKey || event.ctrlKey) return;
		event.preventDefault();
		setRail((split.clientWidth * ui.deskRail) / 100 + step);
		saveUi();
	}
	function resetRail() {
		ui.deskRail = DESK_RAIL_DEFAULT;
		saveUi();
	}

	onMount(() => {
		deskKeys.focusToday = today;
		return () => { deskKeys.focusToday = undefined; };
	});
</script>

<DeskHeader />

{#snippet heading(name: string, label: string, count?: number)}
	<button type="button" class="heading" aria-expanded={opened[name] ?? expanded(name)}
		onclick={() => show(name, !(opened[name] ?? expanded(name)))}>
		<Icon name={(opened[name] ?? expanded(name)) ? 'chevron-down' : 'chevron-right'} />
		{label}
		{#if count !== undefined}<span>{count}</span>{:else}<span class="kbd">Alt+Q</span>{/if}
	</button>
{/snippet}

<div class="split" bind:this={split} style:--rail="{ui.deskRail}%">
	<div class="column">
		<div class="bar">
			{@render heading(DAILY, tr.common.dailyNote)}
			{#if from}
				<button class="btn" onclick={() => goBack(from)}>{backLabel(from)}</button>
			{/if}
		</div>
		<div class="daily" class:closed={!(opened[DAILY] ?? expanded(DAILY))}>
			<div class="date">
				<h1>{date.toLocaleDateString(locale(), { weekday: 'long', day: 'numeric', month: 'long' })} <span>{date.getFullYear()}</span></h1>
				<a class="btn out sq" href={move(-1)} aria-label={tr.desk.previousDay}>‹</a>
				<a class="btn out sq" href={move(1)} aria-label={tr.desk.nextDay}>›</a>
				<button type="button" class="btn out" onclick={today}>{tr.desk.today}</button>
			</div>
			{#key day}
				<NoteEditor bind:this={journal} id="daily" {day} />
			{/key}
		</div>
		{#if data}
			<section>
				{@render heading(PROJECTS, tr.desk.activeProjects, data.projects.length)}
				{#if opened[PROJECTS] ?? expanded(PROJECTS)}
					{#each data.projects as project (project.entry.id)}
						<a class="project" href="/m/desk/note/{project.entry.id}">
							<div class="row"><Icon name="folder" /><b>{project.entry.title || tr.common.untitled}</b>
								<small>{project.entry.customer}</small><strong>{project.total ? tr.desk.plan(project.done, project.total) : ''}</strong></div>
							<div class="phases">
								{#each project.phases as phase, i (i)}
									<div><small>{phaseName(phase.name)} <span>{phase.done} / {phase.total}</span></small>
										<progress max={phase.total} value={phase.done} aria-label={phaseName(phase.name)}></progress></div>
								{/each}
							</div>
						</a>
						{#if project.related}
							<a class="related" href="/m/desk/tasks?sel=entry:{project.entry.id}">{relatedLabel(project.related)}</a>
						{/if}
					{:else}<p>{tr.desk.noActiveProjects}</p>{/each}
				{/if}
			</section>
		{/if}
	</div>
	<!-- A focusable separator is a widget (ARIA window splitter). -->
	<!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
	<div
		class="grip"
		class:dragging
		role="separator"
		aria-orientation="vertical"
		aria-label={tr.desk.widthOfTheRightColumn}
		aria-valuenow={Math.round(ui.deskRail)}
		tabindex="0"
		title={tr.common.dragToResizeDoubleClick}
		onpointerdown={dragStart}
		onpointermove={dragMove}
		onpointerup={dragEnd}
		onpointercancel={dragEnd}
		ondblclick={resetRail}
		onkeydown={resizeKey}
	></div>
	<div class="rail">
		<TaskView embedded overview={!ui.deskTasks} recent={data?.recent} {settle} {adopt} {openDaily}>
			{#snippet tabs()}
				<div class="views" role="group" aria-label={tr.desk.rightColumn}>
					<button type="button" class="btn" class:sel={!ui.deskTasks} aria-pressed={!ui.deskTasks} onclick={() => showTasks(false)}>{tr.common.overview}</button>
					<button type="button" class="btn" class:sel={ui.deskTasks} aria-pressed={ui.deskTasks} onclick={() => showTasks(true)}>
						{tr.desk.allTasks}{#if data}<span class="n">{data.counts.pending}</span>{/if}
					</button>
				</div>
			{/snippet}
		</TaskView>
	</div>
</div>

<style>
	.split { display: grid; grid-template-columns: minmax(0, 1fr) 1px clamp(280px, var(--rail), max(280px, 100% - 420px)); min-height: 0; flex: 1; }
	.grip { position: relative; z-index: 1; background: var(--line); cursor: col-resize; touch-action: none; }
	.grip::before { content: ''; position: absolute; inset: 0 -4px; }
	.grip:hover::before, .grip.dragging::before, .grip:focus-visible::before { background: linear-gradient(90deg, transparent 2px, var(--accent) 2px 6px, transparent 6px); }
	.grip:focus-visible { outline: none; }
	.column { display: flex; flex-direction: column; min-width: 0; overflow: auto; padding: 4px 32px 20px; }
	.views { display: flex; gap: 4px; }
	.n { color: var(--soft); font-size: 12px; font-weight: 400; }
	.rail { display: flex; flex-direction: column; min-width: 0; min-height: 0; background: color-mix(in srgb, var(--bg) 30%, var(--surface)); }
	.daily { flex: 1; min-height: 310px; display: flex; flex-direction: column; }
	.closed { display: none; }
	.date, .row, .heading, .bar, small { display: flex; align-items: center; gap: 10px; }
	.date { margin-top: 5px; gap: 5px; flex-wrap: wrap; }
	h1 { margin-right: auto; font-size: 15px; }
	h1 span { font-weight: 400; color: var(--soft); }
	.date .sq { font-size: 17px; }
	section { border-top: 1px solid var(--line); padding-bottom: 14px; }
	.heading { min-height: 48px; font-weight: 600; font-size: 14px; gap: 8px; }
	.heading :global(.i), .heading span, small, p { color: var(--soft); font-size: 12px; font-weight: 400; }
	.bar { justify-content: space-between; }
	p { margin: 0 0 8px; }
	.row { min-height: 34px; padding: 5px 0; }
	.row b { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 450; }
	.row small { max-width: 40%; overflow: hidden; white-space: nowrap; }
	a:hover, .heading:hover { color: var(--accent); }
	.project { display: block; padding-bottom: 10px; }
	.related { display: inline-block; margin: -4px 0 10px; color: var(--warn); font-size: 12px; }
	.related:hover { text-decoration: underline; }
	.project b { font-weight: 500; }
	.phases { display: grid; grid-template-columns: repeat(auto-fit, minmax(110px, 1fr)); gap: 12px; }
	.phases small { justify-content: space-between; }
	progress { width: 100%; height: 6px; accent-color: var(--accent); }
	@media (max-width: 1050px) {
		.split { display: block; overflow: auto; }
		.grip { display: none; }
		.column { padding-inline: 16px; overflow: visible; }
		.rail { border-top: 1px solid var(--line); }
		.daily { flex: none; height: 52vh; }
	}
</style>
