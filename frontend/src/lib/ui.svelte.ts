// UI layout state that persists across restarts (browser storage of this origin).

export type Theme = 'system' | 'light' | 'dark';

const KEY = 'netdeck.ui';
export const SIDEBAR_DEFAULT = 224;
export const SIDEBAR_MIN = 180;
export const SIDEBAR_MAX = 360;
export const SIDEBAR_ICONS = 52;
/** Share of the right column on the Desk dashboard in percent. */
export const DESK_RAIL_DEFAULT = 41;

interface UiState {
	sidebarWidth: number;
	sidebarIcons: boolean;
	detailsOpen: boolean;
	deskRail: number;
	/** The right column shows all tasks instead of the overview. */
	deskTasks: boolean;
	/** Shown on request: tasks with a future date, and the recently edited notes. */
	deskPlanned: boolean;
	deskRecent: boolean;
	theme: Theme;
}

function load(): UiState {
	const fallback: UiState = {
		sidebarWidth: SIDEBAR_DEFAULT,
		sidebarIcons: false,
		detailsOpen: true,
		deskRail: DESK_RAIL_DEFAULT,
		deskTasks: false,
		deskPlanned: false,
		deskRecent: false,
		theme: 'system'
	};
	try {
		const raw = localStorage.getItem(KEY);
		return raw ? { ...fallback, ...(JSON.parse(raw) as Partial<UiState>) } : fallback;
	} catch {
		return fallback;
	}
}

export const ui = $state<UiState>(load());

export function saveUi(): void {
	try {
		localStorage.setItem(KEY, JSON.stringify(ui));
	} catch {
		// storage unavailable: keep the state for this session only
	}
}

export function applyTheme(): void {
	const root = document.documentElement;
	if (ui.theme === 'system') root.removeAttribute('data-theme');
	else root.dataset.theme = ui.theme;
}
