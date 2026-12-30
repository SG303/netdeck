// The only file that knows Excalidraw and React. Load it through load.ts.
import { language, tr } from '#lib/i18n/index.svelte.ts';
import '@excalidraw/excalidraw/index.css';
import {
	CaptureUpdateAction,
	Excalidraw,
	MainMenu,
	exportToCanvas as exportToCanvasUntyped,
	hashElementsVersion,
	loadFromBlob,
	restoreAppState,
	restoreElements,
	restoreLibraryItems,
	serializeAsJSON
} from '@excalidraw/excalidraw';
import type { NonDeletedExcalidrawElement } from '@excalidraw/excalidraw/element/types';
import type {
	AppState,
	BinaryFileData,
	BinaryFiles,
	ExcalidrawImperativeAPI,
	LibraryItems
} from '@excalidraw/excalidraw/types';
import { createElement } from 'react';
import { createRoot } from 'react-dom/client';
import { flushSync } from 'react-dom';
import type { Drawing, Scene } from './model';
import networkIcons from './network-icons.json';

export type Theme = 'light' | 'dark';

export interface Editor {
	/** `name` becomes the file name of exported pictures. */
	update(theme: Theme, name: string): void;
	/** While locked nothing changes the drawing: no tool keys, editing keys or paste. Pointer
	 *  input has to be kept off the canvas as well. */
	lock(on: boolean): void;
	isEmpty(): boolean;
	/** Changes with every change of the drawing, not with selection, zoom or scrolling. */
	fingerprint(): string;
	/** `known`: file IDs of images netdeck already has, with their names. */
	drawing(known: Record<string, string>): Promise<Drawing>;
	/** Replaces the drawing with the stored one; undo does not go back behind it. `still` is
	 *  asked right before that. False: it said no, and nothing has changed. */
	show(scene: Scene, still: () => boolean): Promise<boolean>;
	style(): Style;
	resetStyle(): void;
	setLibrary(own: unknown[]): void;
	exportImage(): void;
	/** The content of an .excalidraw file. */
	file(): string;
	focus(): void;
	destroy(): void;
}

interface Options {
	theme: Theme;
	name: string;
	scene: Scene | null;
	library: unknown[];
	style: Style;
	onchange: () => void;
	onlibrary: (own: unknown[]) => void;
}

// The package refers to types of this function that it does not ship.
const exportToCanvas = exportToCanvasUntyped as (options: {
	elements: readonly NonDeletedExcalidrawElement[];
	appState: Partial<AppState>;
	files: BinaryFiles;
	exportPadding: number;
	getDimensions: (width: number, height: number) => { width: number; height: number; scale: number };
}) => Promise<HTMLCanvasElement>;

// Readable in a note at its full width.
const PREVIEW = 1280;
const builtin = restoreLibraryItems(networkIcons.libraryItems as never, 'published');
const builtinIds = new Set(builtin.map((item) => item.id));

const withIcons = (own: unknown[]): LibraryItems => [
	...restoreLibraryItems(own as never, 'unpublished'),
	...builtin
];

// Keep tool preferences out of the drawing and its undo history.
const styleFields = {
	strokeColor: 'currentItemStrokeColor',
	backgroundColor: 'currentItemBackgroundColor',
	fillStyle: 'currentItemFillStyle',
	strokeWidth: 'currentItemStrokeWidth',
	strokeStyle: 'currentItemStrokeStyle',
	roughness: 'currentItemRoughness',
	opacity: 'currentItemOpacity',
	fontFamily: 'currentItemFontFamily',
	fontSize: 'currentItemFontSize',
	roundness: 'currentItemRoundness',
	startArrowhead: 'currentItemStartArrowhead',
	endArrowhead: 'currentItemEndArrowhead'
} as const satisfies Record<string, keyof AppState>;

type ToolState = Pick<AppState, (typeof styleFields)[keyof typeof styleFields]>;
export type Style = { [K in keyof typeof styleFields]?: AppState[(typeof styleFields)[K]] };

function toolState(style: Style): Partial<AppState> {
	return Object.fromEntries(
		Object.entries(styleFields)
			.filter(([key]) => key in style)
			.map(([key, field]) => [field, style[key as keyof Style]])
	);
}

const drawingState = ({ viewBackgroundColor, gridModeEnabled, gridSize, gridStep }: Partial<AppState>) => ({
	viewBackgroundColor,
	gridModeEnabled,
	gridSize,
	gridStep
});

function dataUrl(blob: Blob): Promise<string> {
	return new Promise((ok, fail) => {
		const reader = new FileReader();
		reader.onload = () => ok(reader.result as string);
		reader.onerror = () => fail(new Error(tr.sketch.theImageCouldNotBe));
		reader.readAsDataURL(blob);
	});
}

const base64 = (url: string) => url.slice(url.indexOf(',') + 1);

async function loadImages(scene: Scene): Promise<BinaryFileData[]> {
	return Promise.all(
		Object.entries(scene.files).map(async ([id, { name, type }]) => {
			const response = await fetch(`/api/m/sketch/images/${name}`);
			if (!response.ok) throw new Error(tr.sketch.anImageOfTheSketch);
			return { id, mimeType: type, dataURL: await dataUrl(await response.blob()), created: Date.now() };
		})
	) as Promise<unknown> as Promise<BinaryFileData[]>;
}

/** Always light, as on paper; the pages adapt it to the dark theme. */
async function preview(
	elements: readonly NonDeletedExcalidrawElement[],
	appState: Partial<AppState>,
	files: BinaryFiles
): Promise<string | null> {
	if (!elements.length) return null;
	const canvas = await exportToCanvas({
		elements,
		appState: { ...drawingState(appState), exportBackground: true, exportWithDarkMode: false },
		files,
		exportPadding: 24,
		getDimensions: (width, height) => {
			const scale = Math.min(1, PREVIEW / Math.max(width, height));
			return { width: width * scale, height: height * scale, scale };
		}
	});
	const blob = await new Promise<Blob | null>((ok) => canvas.toBlob(ok, 'image/webp', 0.85));
	return blob && base64(await dataUrl(blob));
}

async function toDrawing(
	elements: readonly NonDeletedExcalidrawElement[],
	appState: Partial<AppState>,
	files: BinaryFiles,
	known: Record<string, string>
): Promise<Drawing> {
	const named: Record<string, string> = {};
	const images: Record<string, string> = {};
	for (const element of elements) {
		if (element.type !== 'image' || !element.fileId) continue;
		const id = element.fileId;
		if (known[id]) named[id] = known[id];
		else if (files[id]) images[id] = base64(files[id].dataURL);
	}
	return {
		// A copy: the editor changes its elements in place while the preview is drawn.
		elements: structuredClone(elements) as unknown[],
		app_state: drawingState(appState),
		files: named,
		images,
		// A drawing without a preview is better than a drawing that is not stored.
		preview: await preview(elements, appState, files).catch(() => null)
	};
}

/** The preview of a stored drawing that is not on a canvas. */
export async function renderScene(scene: Scene): Promise<string | null> {
	const elements = restoreElements(scene.elements as never, null, { repairBindings: true });
	const files = await loadImages(scene);
	return preview(
		elements.filter((e): e is typeof e & NonDeletedExcalidrawElement => !e.isDeleted),
		scene.appState,
		Object.fromEntries(files.map((file) => [file.id, file]))
	);
}

/** Reads an .excalidraw file for a new sketch. */
export async function readFile(file: File): Promise<Drawing> {
	const { elements, appState, files } = await loadFromBlob(file, null, null);
	return toDrawing(
		elements.filter((e): e is typeof e & NonDeletedExcalidrawElement => !e.isDeleted),
		appState,
		files,
		{}
	);
}

/** Resolves once the stored drawing is on the canvas. */
export async function mount(target: HTMLElement, options: Options): Promise<Editor> {
	const files = options.scene ? await loadImages(options.scene) : [];
	const root = createRoot(target);
	let canvas!: ExcalidrawImperativeAPI;
	let live = false;
	// Set while a stored drawing is loaded: the change it causes is not one of the user.
	let loaded: (() => void) | null;
	const settle = () => new Promise<void>((ok) => (loaded = ok));
	let library = JSON.stringify(options.library);

	const { DefaultItems } = MainMenu;
	const menu = createElement(
		MainMenu,
		null,
		createElement(DefaultItems.SearchMenu),
		createElement(DefaultItems.Help),
		createElement(DefaultItems.ClearCanvas),
		createElement(MainMenu.Separator),
		createElement(DefaultItems.ChangeCanvasBackground)
	);
	const initialData = {
		elements: (options.scene?.elements ?? []) as never,
		appState: { ...options.scene?.appState, ...toolState(options.style) },
		files: Object.fromEntries(files.map((file) => [file.id, file])),
		libraryItems: withIcons(options.library),
		scrollToContent: true
	};

	let locked = false;
	let look = { theme: options.theme, name: options.name };
	const render = (theme: Theme, name: string) => {
		look = { theme, name };
		root.render(
			createElement(
				Excalidraw,
				{
					theme,
					name,
					// Unset when unlocked, so the view mode of Excalidraw stays the user's own.
					viewModeEnabled: locked || undefined,
					langCode: language() === 'de' ? 'de-DE' : 'en',
					autoFocus: true,
					// Tool keys also work after a click into the header or a panel. Input fields keep theirs.
					handleKeyboardGlobally: true,
					aiEnabled: false,
					// Embedded web pages would need outside requests.
					validateEmbeddable: false,
					// Files go through netdeck: import in the overview, export in the header.
					UIOptions: { canvasActions: { loadScene: false, saveToActiveFile: false, export: false } },
					excalidrawAPI: (api) => (canvas = api),
					initialData,
					onChange: () => {
						if (loaded) {
							loaded();
							loaded = null;
						} else if (live) options.onchange();
					},
					onLibraryChange: (items) => {
						if (!live) return;
						const own = items.filter((item) => !builtinIds.has(item.id));
						const text = JSON.stringify(own);
						if (text === library) return;
						library = text;
						options.onlibrary(own);
					}
				},
				menu
			)
		);
	};
	const ready = settle();
	render(options.theme, options.name);
	await ready;

	const fit = () => {
		if (canvas.getSceneElements().length) canvas.scrollToContent(undefined, { fitToContent: true, animate: false });
	};
	fit();
	live = true;

	return {
		update: render,
		lock(on) {
			locked = on;
			// At once: the next key press must already find the canvas locked.
			flushSync(() => render(look.theme, look.name));
		},
		isEmpty: () => !canvas.getSceneElements().length,
		fingerprint: () =>
			JSON.stringify([hashElementsVersion(canvas.getSceneElements()), drawingState(canvas.getAppState())]),
		drawing: (known) =>
			toDrawing(canvas.getSceneElements(), canvas.getAppState(), canvas.getFiles(), known),
		async show(scene, still) {
			const images = await loadImages(scene);
			if (!still()) return false;
			canvas.addFiles(images);
			const shown = settle();
			canvas.updateScene({
				elements: restoreElements(scene.elements as never, null),
				appState: scene.appState as never,
				captureUpdate: CaptureUpdateAction.NEVER
			});
			const history: { clear: () => void } = canvas.history;
			history.clear();
			await shown;
			return true;
		},
		style() {
			const state = canvas.getAppState();
			return Object.fromEntries(Object.entries(styleFields).map(([key, field]) => [key, state[field]]));
		},
		resetStyle() {
			const defaults = restoreAppState({}, null);
			canvas.updateScene({
				appState: Object.fromEntries(
					Object.values(styleFields).map((field) => [field, defaults[field]])
				) as ToolState,
				captureUpdate: CaptureUpdateAction.NEVER
			});
		},
		setLibrary(own) {
			library = JSON.stringify(own);
			void canvas.updateLibrary({ libraryItems: withIcons(own), merge: false });
		},
		exportImage: () =>
			canvas.updateScene({
				appState: { openDialog: { name: 'imageExport' }, exportWithDarkMode: false, exportBackground: true }
			}),
		file: () => serializeAsJSON(canvas.getSceneElements(), canvas.getAppState(), canvas.getFiles(), 'local'),
		focus: () => target.querySelector<HTMLElement>('.excalidraw')?.focus(),
		destroy() {
			live = false;
			root.unmount();
		}
	};
}
