// Copies the Excalidraw canvas fonts into static/excalidraw, so that the editor
// never asks a CDN for them. The Chinese font (13 MB) is left out.
import { cpSync, rmSync } from 'node:fs';
import { join, sep } from 'node:path';

const root = join(import.meta.dirname, '..');
const source = join(root, 'node_modules/@excalidraw/excalidraw/dist/prod/fonts');
const target = join(root, 'static/excalidraw/fonts');

rmSync(target, { recursive: true, force: true });
cpSync(source, target, {
	recursive: true,
	filter: (path) => !path.split(sep).includes('Xiaolai')
});
console.log('Excalidraw fonts copied to static/excalidraw.');
