import type { ModuleInfo } from '#lib/types.ts';
import { saveUi, ui, type Language } from '#lib/ui.svelte.ts';
import { de, type Texts } from './de';
import { en } from './en';

export type { Language } from '#lib/ui.svelte.ts';

// Reading a text reads the language from `ui`, so every component that shows one draws it
// again when the language changes. Nothing is mounted again: what is being typed stays.
// A text read once, for example in a constant at module level, would keep its language.
// Use a getter, a function or $derived there.

export const LANGUAGES: { id: Language; label: string }[] = [
	{ id: 'de', label: 'Deutsch' }, // stays German
	{ id: 'en', label: 'English' }
];

const texts: Record<Language, Texts> = { de, en };

/** The texts of the current language by area, for example `tr.desk.today`. */
export const tr = new Proxy(de, {
	get: (_, area) => texts[ui.language][area as keyof Texts]
});

/** For Intl and dates: Swiss formats in both languages. */
export const locale = () => (ui.language === 'de' ? 'de-CH' : 'en-CH');

export const language = () => ui.language;

export function setLanguage(language: Language): void {
	ui.language = language;
	saveUi();
}

/** The server sends the names of the modules in German. */
export const localModule = (module: ModuleInfo): ModuleInfo => ({ ...module, ...tr.modules[module.id] });
