import { MediaQuery } from 'svelte/reactivity';
import { ui } from '#lib/ui.svelte.ts';

const light = new MediaQuery('(prefers-color-scheme: light)');

export function theme(): 'light' | 'dark' {
	return ui.theme === 'system' ? (light.current ? 'light' : 'dark') : ui.theme;
}
