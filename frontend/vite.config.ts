import { defineConfig } from 'vitest/config';
import adapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';
import type { Plugin } from 'vite';
import { GERMAN } from './vendor/excalidraw-german.ts';

/** Adapts the bundled Excalidraw to netdeck. Every change must still find its place, so an
 *  update that moves one of them stops the build instead of shipping without it. */
function excalidraw(): Plugin {
	const changes: { what: string; find: RegExp; put: string }[] = [
		{
			what: 'no CDN address for fonts',
			find: /return (\w+)\.push\(new URL\(\w+,\w+\.ASSETS_FALLBACK_URL\)\),\1/,
			put: 'return $1'
		},
		{
			what: 'images up to 10 MB',
			find: /=1440,(\w+)=4\*1024\*1024/,
			put: '=1440,$1=10*1024*1024'
		},
		{
			// Screenshots stay sharp, and shrinking them needs blob: images, which the CSP blocks.
			what: 'images in their original size',
			find: /try\{(\w+)=await \w+\(\1,\{maxWidthOrHeight:\w+\}\)\}catch\(\w+\)\{console\.error\("Error trying to resizing[^}]*\}/,
			put: ''
		},
		{
			// It needs WebAssembly, which the CSP blocks. SVG exports embed the whole font.
			what: 'no font subsetting in a worker',
			find: /typeof Worker<"u",(\w+)=async/,
			put: '!1,$1=async'
		},
		{
			what: 'no font subsetting',
			find: /^[^]*Skipped glyph subsetting[^]*export\{\w+ as a,\w+ as b,\w+ as c,\w+ as d\};[^]*$/,
			put: `export const a = { Subset: 'SUBSET' };
				export const d = async (font) => 'data:font/woff2;base64,' + btoa(
					Array.from(new Uint8Array(font), (byte) => String.fromCharCode(byte)).join(''));
				export const b = d;
				export const c = async (font) => font;`
		},
		{ what: 'Swiss spelling', find: /"Vergr\\xF6\\xDFern"/, put: '"Vergr\\xF6ssern"' },
		{ what: 'the name of the bundled icons', find: /Excalidraw Bibliothek/, put: 'Netzwerk-Symbole' },
		{ what: 'the English name of the bundled icons', find: /Excalidraw Library/, put: 'Network icons' }
	];
	const done = new Set<string>();
	let used = false;
	return {
		name: 'netdeck-excalidraw',
		apply: 'build',
		buildStart() {
			done.clear();
			used = false;
		},
		transform(code, id) {
			if (!id.includes('@excalidraw/excalidraw/dist/') || !id.endsWith('.js')) return;
			const locale = id.includes('/locales/');
			if (locale && !id.includes('/de-DE')) return;
			used = true;
			for (const { what, find, put } of changes) {
				if (!find.test(code)) continue;
				code = code.replace(find, put);
				done.add(what);
			}
			// The German translation lacks these texts and falls back to the English ones, which
			// therefore answer in German too. Excalidraw keeps its language in the lang attribute.
			if (code.includes('title:"Find on canvas"'))
				for (const [key, english, german] of GERMAN) {
					const at = [`,${key}:"${english}"`, `{${key}:"${english}"`].find((text) => code.includes(text));
					if (!at) this.error(`Excalidraw changed: no text "${english}"`);
					const text = `document.documentElement.lang.startsWith("de")?"${german}":"${english}"`;
					code = code.replace(at, () => `${at[0]}get ${key}(){return ${text}}`);
				}
			if (locale) code = code.replaceAll('\\xDF', 'ss');
			return { code, map: null };
		},
		buildEnd(error) {
			const missing = changes.filter(({ what }) => !done.has(what));
			if (used && !error && missing.length)
				this.error(`Excalidraw changed, not applied: ${missing.map((m) => m.what).join(', ')}`);
		}
	};
}

export default defineConfig({
	// The CSP allows no data: fonts.
	build: { assetsInlineLimit: (file) => (file.endsWith('.woff2') ? false : undefined) },
	plugins: [
		excalidraw(),
		sveltekit({
			compilerOptions: {
				// Force runes mode for the project, except for libraries. Can be removed in svelte 6.
				runes: ({ filename }) =>
					filename.split(/[/\\]/).includes('node_modules') ? undefined : true
			},
			// Single-page app bundled into the Python package; the server falls back
			// to index.html for every route that is not a file.
			adapter: adapter({
				pages: '../src/netdeck/static',
				assets: '../src/netdeck/static',
				fallback: 'index.html'
			})
		})
	],
	test: {
		expect: { requireAssertions: true },
		projects: [
			{
				extends: './vite.config.ts',
				test: {
					name: 'unit',
					environment: 'node',
					include: ['src/**/*.{test,spec}.{js,ts}']
				}
			}
		]
	}
});
