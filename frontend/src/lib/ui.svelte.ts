// UI layout state that persists across restarts (browser storage of this origin).

export type Theme = 'system' | 'light' | 'dark';
export type Language = 'de' | 'en';

const KEY = 'netdeck.ui';
export const SIDEBAR_DEFAULT = 248;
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
	language: Language;
}

/** Without a stored choice: installations from before there was a choice stay German, new ones
 *  follow the browser. The server marks them in the page (`data-language="browser"`). */
function defaultLanguage(stored: boolean): Language {
	if (stored || document.documentElement.dataset.language !== 'browser') return 'de';
	return navigator.language.toLowerCase().startsWith('en') ? 'en' : 'de';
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
		theme: 'system',
		language: 'de'
	};
	try {
		const raw = localStorage.getItem(KEY);
		const stored = raw ? (JSON.parse(raw) as Partial<UiState>) : {};
		return { ...fallback, language: defaultLanguage(raw !== null), ...stored };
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

/** Another tab changed the language: this one follows, with everything that is open in it. */
export function followLanguage(event: StorageEvent): void {
	if (event.key === KEY) ui.language = load().language;
}

export function applyLanguage(): void {
	document.documentElement.lang = ui.language === 'de' ? 'de-CH' : 'en';
}

export function applyTheme(): void {
	const root = document.documentElement;
	if (ui.theme === 'system') root.removeAttribute('data-theme');
	else root.dataset.theme = ui.theme;
}
