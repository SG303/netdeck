// Image paste and drop: the file is read as base64, stored by the server and
// referenced by its hash. No blob: URLs are involved.
import { tr } from '#lib/i18n/index.svelte.ts';
import { StateEffect, StateField, type Extension } from '@codemirror/state';
import { Decoration, EditorView, WidgetType, type DecorationSet } from '@codemirror/view';
import { api } from '#lib/api.ts';
import { readBase64 } from './file';

const LIMIT = 10 * 1024 * 1024;
const TYPES = ['image/png', 'image/jpeg', 'image/webp', 'image/gif'];

class Pending extends WidgetType {
	toDOM() {
		const span = document.createElement('span');
		span.className = 'cm-pending';
		span.textContent = tr.desk.savingImage;
		return span;
	}
}

const begin = StateEffect.define<{ id: object; pos: number }>({
	map: ({ id, pos }, change) => ({ id, pos: change.mapPos(pos) })
});
const finish = StateEffect.define<object>();

const idOf = (deco: Decoration) => (deco.spec as { id: object }).id;

// Placeholders follow the text while an upload runs.
const pending = StateField.define<DecorationSet>({
	create: () => Decoration.none,
	update(set, tr) {
		set = set.map(tr.changes);
		for (const effect of tr.effects) {
			if (effect.is(begin)) {
				const { id, pos } = effect.value;
				set = set.update({
					add: [Decoration.widget({ widget: new Pending(), side: 1, id }).range(pos)]
				});
			} else if (effect.is(finish)) {
				set = set.update({ filter: (_from, _to, deco) => idOf(deco) !== effect.value });
			}
		}
		return set;
	},
	provide: (field) => EditorView.decorations.from(field)
});

function placeOf(view: EditorView, id: object): number | null {
	const cursor = view.state.field(pending).iter();
	for (; cursor.value; cursor.next()) if (idOf(cursor.value) === id) return cursor.from;
	return null;
}

async function upload(view: EditorView, file: File, id: object, onerror: (text: string) => void) {
	try {
		if (!TYPES.includes(file.type)) throw new Error(tr.desk.onlyPngJpegWebpOr);
		if (file.size > LIMIT) throw new Error(tr.desk.imageLargerThan10Mb);
		const { path } = await api.post<{ path: string }>('/api/m/desk/images', {
			image: await readBase64(file)
		});
		const at = placeOf(view, id);
		if (at === null) return;
		const insert = `![](${path})`;
		const { main } = view.state.selection;
		view.dispatch({
			changes: { from: at, insert },
			effects: finish.of(id),
			selection: main.empty && main.head === at ? { anchor: at + insert.length } : undefined,
			scrollIntoView: true,
			userEvent: 'input.paste'
		});
	} catch (error) {
		view.dispatch({ effects: finish.of(id) });
		onerror(error instanceof Error ? error.message : tr.desk.theImageCouldNotBe);
	}
}

export function imageUpload(onerror: (text: string) => void): Extension {
	const take = async (view: EditorView, files: File[], pos: number) => {
		// Mark every place first, then send one request per image.
		const jobs = files.map((file) => ({ file, id: {} }));
		view.dispatch({ effects: jobs.map(({ id }) => begin.of({ id, pos })) });
		for (const { file, id } of jobs) await upload(view, file, id, onerror);
	};
	return [
		pending,
		EditorView.domEventHandlers({
			paste(event, view) {
				const data = event.clipboardData;
				const files = [...(data?.files ?? [])];
				// Excel and Word add a picture of the copied text; the text wins.
				if (!files.length || data?.getData('text/plain')) return false;
				event.preventDefault();
				void take(view, files, view.state.selection.main.to);
				return true;
			},
			drop(event, view) {
				const files = [...(event.dataTransfer?.files ?? [])];
				if (!files.length) return false;
				event.preventDefault();
				const pos = view.posAtCoords({ x: event.clientX, y: event.clientY }, false);
				view.dispatch({ selection: { anchor: pos } });
				view.focus();
				void take(view, files, pos);
				return true;
			}
		})
	];
}
