import { MediaQuery } from 'svelte/reactivity';
import { ui } from './ui.svelte';

const light = new MediaQuery('(prefers-color-scheme: light)');

/** The theme in effect, for content that the design tokens of app.css do not reach. */
export function theme(): 'light' | 'dark' {
	return ui.theme === 'system' ? (light.current ? 'light' : 'dark') : ui.theme;
}
