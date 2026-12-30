<script lang="ts">
	import { localModule, tr } from '#lib/i18n/index.svelte.ts';
	import '@fontsource-variable/jetbrains-mono';
	import '../tokens.css';
	import '../app.css';
	import { afterNavigate, goto } from '$app/navigation';
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import { MediaQuery } from 'svelte/reactivity';
	import type { LayoutProps } from './$types';
	import { api } from '#lib/api.ts';
	import { asked, reply } from '#lib/ask.svelte.ts';
	import Ask from '#lib/components/Ask.svelte';
	import Icon from '#lib/components/Icon.svelte';
	import Mark from '#lib/components/Mark.svelte';
	import Offline from '#lib/components/Offline.svelte';
	import Toast from '#lib/components/Toast.svelte';
	import NewTask from './m/desk/NewTask.svelte';
	import { deskKeys } from './m/desk/shortcuts.svelte';
	import { drawPreview } from './m/sketch/previews';
	import Sketch from './m/sketch/Sketch.svelte';
	import { connect, connection, subscribe } from '#lib/events.svelte.ts';
	import { openSessions, startPingState, totalMissing } from '#lib/ping.svelte.ts';
	import { drawPreviewsWith, sketchpad } from '#lib/sketches.svelte.ts';
	import { title } from '#lib/title.svelte.ts';
	import type { ModuleInfo } from '#lib/types.ts';
	import {
		SIDEBAR_DEFAULT,
		SIDEBAR_ICONS,
		SIDEBAR_MAX,
		SIDEBAR_MIN,
		applyLanguage,
		applyTheme,
		followLanguage,
		saveUi,
		ui
	} from '#lib/ui.svelte.ts';

	let { children }: LayoutProps = $props();

	let served = $state.raw<ModuleInfo[]>([]);
	const modules = $derived(served.map(localModule));
	let version = $state('');
	let offline = $state(false);
	let retryIn = $state(3);
	let flyout = $state(false);
	let dragging = $state(false);

	const missing = $derived(totalMissing());
	const sessions = $derived(openSessions());
	const path = $derived(page.url.pathname);

	async function loadShell() {
		try {
			served = await api.get<ModuleInfo[]>('/api/modules');
			version = (await api.get<{ version: string }>('/api/health')).version;
		} catch {
			// handled by the offline check
		}
	}

	async function checkHealth(): Promise<boolean> {
		try {
			const response = await fetch('/api/health', { cache: 'no-store' });
			return response.ok;
		} catch {
			return false;
		}
	}

	// When the event stream drops, check whether the server is gone.
	$effect(() => {
		if (connection.online) {
			offline = false;
			return;
		}
		const check = setTimeout(() => {
			void checkHealth().then((ok) => {
				if (!connection.online && !ok) offline = true;
			});
		}, 1500);
		return () => clearTimeout(check);
	});

	$effect(() => {
		if (!offline) return;
		retryIn = 3;
		const tick = setInterval(() => {
			retryIn -= 1;
			if (retryIn <= 0) {
				retryIn = 3;
				void checkHealth().then((ok) => ok && location.reload());
			}
		}, 1000);
		return () => clearInterval(tick);
	});

	$effect(() => {
		document.title = missing > 0 ? `(${missing}) ${title()}` : title();
		const nav = navigator as Navigator & {
			setAppBadge?: (n: number) => Promise<void>;
			clearAppBadge?: () => Promise<void>;
		};
		if (missing > 0) void nav.setAppBadge?.(missing).catch(() => {});
		else void nav.clearAppBadge?.().catch(() => {});
	});

	$effect(applyLanguage);

	onMount(() => {
		applyTheme();
		// A new installation keeps the language it started with, also for the offline page.
		saveUi();
		drawPreviewsWith(drawPreview);
		connect();
		void loadShell();
		const stopPing = startPingState();
		const offRestore = subscribe(['core.restored'], () => location.reload());
		return () => {
			stopPing();
			offRestore();
		};
	});

	// A question belongs to the page that asked it.
	afterNavigate(() => reply(false));

	function onKey(event: KeyboardEvent) {
		if (asked.question) return;
		const key = event.key.toLowerCase();
		if (event.ctrlKey && !event.altKey && !event.shiftKey && key === 'b') {
			event.preventDefault();
			if (compact) return;
			ui.sidebarIcons = !ui.sidebarIcons;
			saveUi();
		} else if (event.ctrlKey && event.altKey && key === 'b') {
			event.preventDefault();
			ui.detailsOpen = !ui.detailsOpen;
			saveUi();
		} else if (event.altKey && !event.ctrlKey && /^Digit[1-9]$/.test(event.code)) {
			const index = Number(event.code.slice(5)) - 1;
			const target = index === 0 ? '/' : modules[index - 1]?.path;
			if (target) {
				event.preventDefault();
				void goto(target);
			}
		}
	}

	// Desk shortcuts work everywhere, also inside an editor in every Vim mode, so
	// they run in the capture phase. AltGr reports Ctrl+Alt on Windows: skip it.
	function onDeskKey(event: KeyboardEvent) {
		if (!event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
		if (!['KeyN', 'KeyT', 'KeyQ'].includes(event.code)) return;
		if (document.querySelector('dialog[open]')) return;
		event.preventDefault();
		event.stopPropagation();
		if (event.repeat) return;
		if (event.code === 'KeyN') void goto('/m/desk/note/new');
		else if (event.code === 'KeyQ') {
			if (deskKeys.focusToday) deskKeys.focusToday();
			else void goto('/m/desk?focus=daily');
		} else deskKeys.newTask = true;
	}

	function startResize(event: PointerEvent) {
		event.preventDefault();
		dragging = true;
		const move = (e: PointerEvent) => {
			const width = e.clientX;
			if (width < SIDEBAR_MIN - 40) {
				ui.sidebarIcons = true;
			} else {
				ui.sidebarIcons = false;
				ui.sidebarWidth = Math.min(SIDEBAR_MAX, Math.max(SIDEBAR_MIN, width));
			}
		};
		const up = () => {
			dragging = false;
			window.removeEventListener('pointermove', move);
			window.removeEventListener('pointerup', up);
			saveUi();
		};
		window.addEventListener('pointermove', move);
		window.addEventListener('pointerup', up);
	}

	function resetWidth() {
		ui.sidebarIcons = false;
		ui.sidebarWidth = SIDEBAR_DEFAULT;
		saveUi();
	}

	function isActive(href: string): boolean {
		return href === '/' ? path === '/' : path === href || path.startsWith(href + '/');
	}

	// Half a screen: the content needs the space. The saved width stays for wide windows.
	const narrow = new MediaQuery('(max-width: 820px)');
	const compact = $derived(narrow.current);
	const icons = $derived(compact || ui.sidebarIcons);
	const sidebarWidth = $derived(icons ? SIDEBAR_ICONS : ui.sidebarWidth);
</script>

<svelte:window onkeydown={onKey} onkeydowncapture={onDeskKey} onstorage={followLanguage} />

<a class="skip" href="#main">{tr.app.skipToContent}</a>
<div
	class="canvas"
	class:icons
	class:compact
	class:dragging
	style:grid-template-columns="{sidebarWidth}px 1fr"
>
	<aside class="side" aria-label={tr.app.navigation}>
		<div class="ws"><Mark /><span class="lbl">netdeck</span></div>
		<a class="it" class:on={isActive('/')} href="/" title={tr.app.homeAlt1}>
			<Icon name="home" /><span class="lbl">{tr.app.home}</span>
		</a>
		{#each modules as module, index (module.id)}
			{@const shortcut = `Alt+${index + 2}`}
			{#if module.id === 'ping'}
				<!-- svelte-ignore a11y_no_static_element_interactions -->
				<div
					class="hoverzone"
					onmouseenter={() => (flyout = icons)}
					onmouseleave={() => (flyout = false)}
				>
					<a
						class="it"
						class:on={isActive(module.path) && !sessions.some((s) => path === `/m/ping/${s.id}`)}
						href={module.path}
						title="{module.name}  {shortcut}"
					>
						<Icon name={module.icon} /><span class="lbl">{module.name}</span>
						{#if missing > 0}
							<span class="cnt"><span class="p down"></span>{missing}</span>
							<span class="bdg" aria-label={tr.common.missing(missing)}>{missing}</span>
						{/if}
					</a>
					{#each sessions as s (s.id)}
						<a class="it sub" class:on={path === `/m/ping/${s.id}`} href="/m/ping/{s.id}">
							<span class="sublbl">{s.name}</span>
							{#if s.status === 'prep'}
								<span class="cnt" title={tr.common.preparation}><span class="ss prep sm"></span></span>
							{:else}
								<span class="cnt" class:ok={s.counts.missing === 0}>{s.counts.missing}</span>
							{/if}
						</a>
					{/each}
					{#if flyout && icons}
						<div class="fly">
							<div class="ft">{module.name}<span>{shortcut}</span></div>
							{#each sessions as s (s.id)}
								<a class="fi" class:on={path === `/m/ping/${s.id}`} href="/m/ping/{s.id}">
									{s.name}
									{#if s.status === 'prep'}
										<b class="ok">{tr.common.preparation}</b>
									{:else if s.counts.missing > 0}
										<b>{tr.common.missing(s.counts.missing)}</b>
									{:else}
										<b class="ok">{tr.app.allThere}</b>
									{/if}
								</a>
							{:else}
								<span class="fi">{tr.app.noOpenSessions}</span>
							{/each}
						</div>
					{/if}
				</div>
			{:else}
				<a class="it" class:on={isActive(module.path)} href={module.path} title="{module.name}  {shortcut}">
					<Icon name={module.icon} /><span class="lbl">{module.name}</span>
				</a>
			{/if}
		{/each}
		<div class="foot">
			<a class="it" class:on={isActive('/settings')} href="/settings" title={tr.common.settings}>
				<Icon name="settings" /><span class="lbl">{tr.common.settings}</span>
			</a>
			{#if version}<div class="ver">{tr.common.version(version)}</div>{/if}
		</div>
		<!-- svelte-ignore a11y_no_static_element_interactions -->
		<div
			class="grip"
			title={tr.common.dragToResizeDoubleClick}
			onpointerdown={startResize}
			ondblclick={resetWidth}
		></div>
	</aside>
	<main class="inset" id="main" tabindex="-1">
		{#if offline}
			<Offline seconds={retryIn} onretry={async () => (await checkHealth()) && location.reload()} />
		{:else}
			<div class="content" inert={Boolean(sketchpad.request)}>{@render children()}</div>
			{#if sketchpad.request}
				{#key sketchpad.request}
					<div class="over"><Sketch id={sketchpad.request.id ?? 'new'} pad={sketchpad.request} /></div>
				{/key}
			{/if}
		{/if}
	</main>
</div>
<Toast />
<Ask />
<NewTask />

<style>
	.skip {
		position: absolute;
		left: 8px;
		top: -60px;
		z-index: 30;
		padding: 8px 12px;
		border-radius: 6px;
		background: var(--fill);
		color: var(--fill-on);
	}
	.skip:focus {
		top: 8px;
	}
	.inset:focus {
		outline: none;
	}
	.canvas {
		height: 100vh;
		display: grid;
		background: var(--bg);
		overflow: hidden;
	}
	.canvas.dragging {
		cursor: col-resize;
		user-select: none;
	}
	.content {
		display: contents;
	}
	/* A sketch opened from another page, which stays as it is below. */
	.over {
		position: absolute;
		inset: 0;
		z-index: 10;
		display: flex;
		flex-direction: column;
		background: var(--surface);
	}
	.inset {
		position: relative;
		margin: 8px 8px 8px 0;
		background: var(--surface);
		border: 1px solid var(--line);
		border-radius: 8px;
		display: flex;
		flex-direction: column;
		min-width: 0;
		min-height: 0;
		overflow: hidden;
	}
	.side {
		display: flex;
		flex-direction: column;
		padding: 10px 8px 12px 10px;
		gap: 1px;
		position: relative;
		min-width: 0;
	}
	.ws {
		display: flex;
		align-items: center;
		gap: 9px;
		height: 36px;
		padding: 0 8px;
		font-weight: 600;
		font-size: 13.5px;
		margin-bottom: 10px;
	}
	.it {
		height: 30px;
		display: flex;
		align-items: center;
		gap: 10px;
		padding: 0 8px;
		border-radius: 6px;
		color: var(--soft);
		font-weight: 500;
		min-width: 0;
	}
	.it:hover {
		background: var(--hover);
	}
	.it :global(.i) {
		color: var(--soft);
	}
	.it.on {
		background: var(--surface-2);
		color: var(--ink);
		box-shadow: inset 3px 0 0 var(--accent);
		border-radius: 0 6px 6px 0;
	}
	.it.on :global(.i) {
		color: var(--ink);
	}
	.lbl,
	.sublbl {
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.cnt {
		margin-left: auto;
		display: inline-flex;
		align-items: center;
		gap: 6px;
		color: var(--critical);
		font-weight: 500;
	}
	.cnt.ok {
		color: var(--soft);
		font-weight: 400;
	}
	.sub {
		padding-left: 34px;
	}
	.sub.on {
		background: var(--surface-2);
		color: var(--ink);
	}
	.foot {
		margin-top: auto;
	}
	.ver {
		color: var(--soft);
		font-size: 12px;
		padding: 8px 8px 0;
	}
	.grip {
		position: absolute;
		top: 0;
		bottom: 0;
		right: -6px;
		width: 8px;
		cursor: col-resize;
		z-index: 2;
	}
	.grip:hover,
	.dragging .grip {
		background: linear-gradient(90deg, transparent 2px, var(--accent) 2px 6px, transparent 6px);
		opacity: 0.9;
	}
	.hoverzone {
		position: relative;
		display: flex;
		flex-direction: column;
		gap: 1px;
	}
	.bdg {
		display: none;
	}

	.compact .grip,
	.compact :global(.hdr .tg) {
		display: none;
	}

	/* Icon-only sidebar */
	.icons .side {
		padding: 10px 8px 12px 8px;
		align-items: center;
	}
	.icons .ws {
		padding: 0;
		justify-content: center;
		width: 36px;
	}
	.icons .lbl,
	.icons .cnt,
	.icons .sub,
	.icons .ver {
		display: none;
	}
	.icons .it {
		width: 36px;
		height: 34px;
		padding: 0;
		justify-content: center;
		position: relative;
	}
	.icons .it :global(.i) {
		width: 18px;
		height: 18px;
	}
	.icons .bdg {
		display: block;
		position: absolute;
		top: 2px;
		right: 0;
		min-width: 15px;
		height: 15px;
		padding: 0 3px;
		border-radius: 4px;
		background: var(--critical);
		color: var(--accent-on);
		font: 600 10px/15px var(--font);
		text-align: center;
	}
	.icons .it.on {
		background: var(--surface-2);
		box-shadow: inset 3px 0 0 var(--accent);
		border-radius: 0 6px 6px 0;
	}
	.fly {
		position: absolute;
		left: 42px;
		top: 0;
		z-index: 10;
		background: var(--surface-2);
		border: 1px solid var(--line-strong);
		border-radius: 8px;
		padding: 6px;
		min-width: 230px;
		box-shadow: var(--shadow);
	}
	.ft {
		display: flex;
		justify-content: space-between;
		padding: 4px 8px 6px;
		font-weight: 500;
	}
	.ft span {
		color: var(--soft);
		font-weight: 400;
	}
	.fi {
		display: flex;
		justify-content: space-between;
		align-items: center;
		gap: 12px;
		height: 28px;
		padding: 0 8px;
		border-radius: 5px;
		color: var(--soft);
		white-space: nowrap;
	}
	a.fi:hover,
	.fi.on {
		background: var(--hover);
		color: var(--ink);
	}
	.fi b {
		font-weight: 500;
		color: var(--critical);
	}
	.fi b.ok {
		color: var(--soft);
		font-weight: 400;
	}
</style>
