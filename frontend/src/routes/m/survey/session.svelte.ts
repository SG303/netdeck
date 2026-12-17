import { api, ApiError } from '#lib/api.ts';
import { base, newId, type Photo, type Question, changes, errorText, merge, type Review, type Task, type Data, type Fields, type Saved, type Answer, type Evaluation } from './model';

export class Session {
	readonly url: string;
	data!: Data;
	evaluation!: Evaluation;
	readonly generation: number;
	promotable: string[];
	library: Saved['library'];
	notice = $state('');
	private uploads: { id: string; target: string; file: File }[] = [];
	uploading = $state(false);
	photoError = $state('');
	private revision: number;

	checkpoint() { return { revision: this.revision, generation: this.generation }; }
	private saved: Data;
	private confirmations: string[] = [];
	private timer?: ReturnType<typeof setTimeout>;
	private saving?: Promise<boolean>;
	error = $state('');
	conflict = $state(false);
	pending = $state(false);
	remote = $state.raw<Saved | null>(null);

	constructor(id: string, initial: Saved) {
		this.url = base + '/projects/' + id;
		this.generation = initial.generation;
		this.promotable = $state.raw(initial.promotable);
		this.library = $state.raw(initial.library);
		this.revision = initial.revision;
		this.saved = initial.data;
		this.data = $state.raw(initial.data);
		this.evaluation = $state.raw(initial.evaluation);
	}

	edit(update: Partial<Data>) {
		this.data = { ...this.data, ...update };
		this.pending = true;
		clearTimeout(this.timer);
		if (!this.conflict) this.timer = setTimeout(() => void this.flush(), 250);
	}

	fields(update: Partial<Fields>) {
		this.edit({ fields: { ...this.data.fields, ...update } });
	}

	answer(key: string, answer: Answer | null) {
		const answers = { ...this.data.answers };
		if (answer) answers[key] = answer;
		else delete answers[key];
		this.edit({ answers });
	}

	confirm(key: string) {
		this.confirmations.push(key);
		this.edit({});
		void this.flush();
	}

	review(key: string, status: Review['status'], reason = '') {
		this.edit({ reviews: { ...this.data.reviews, [key]: { status, reason } } });
		void this.flush();
	}

	task(key: string, task: Task) {
		this.edit({ tasks: { ...this.data.tasks, [key]: task } });
		void this.flush();
	}

	upload(target: string, files: File[]) {
		this.photoError = '';
		for (const file of files) {
			if (file.size > 20 * 1024 * 1024) { this.photoError = 'Bilder über 20 MiB wurden ausgelassen.'; continue; }
			this.uploads.push({ target, id: newId(), file });
		}
		if (this.uploads.length) {
			this.pending = this.uploading = true;
			void this.flush();
		}
	}

	async addQuestion(question?: Question, publish = false, promote?: string) {
		if (!await this.flush()) throw Error(this.error);
		await api.post(this.url + '/questions', { question, publish, promote, revision: this.revision, generation: this.generation });
		if (promote) this.promotable = this.promotable.filter(id => id !== promote);
		if (question) window.location.reload();
	}

	private async sendPhoto() {
		const { target, id, file } = this.uploads[0];
		try {
			const image = await new Promise<string>((resolve, reject) => {
				const reader = new FileReader();
				reader.onload = () => resolve((reader.result as string).split(',')[1]);
				reader.onerror = () => reject(new ApiError(422, 'Foto konnte nicht gelesen werden.'));
				reader.readAsDataURL(file);
			});
			const { revision, photo } = await api.post<{ revision: number; photo: Photo }>(this.url + '/photos', { revision: this.revision, generation: this.generation, id, target, image });
			this.revision = revision;
			const add = (d: Data) => ({ ...d, photos: { ...d.photos, [id]: photo } });
			const previous = this.saved;
			this.saved = add(previous);
			this.data = this.data === previous ? this.saved : add(this.data);
		} catch (e) {
			if (!(e instanceof ApiError) || ![422, 413].includes(e.status)) throw e;
			this.photoError = errorText(e);
		}
		this.uploads.shift();
		this.uploading = !!this.uploads.length;
	}

	flush(): Promise<boolean> {
		clearTimeout(this.timer);
		if (this.conflict) return Promise.resolve(false);
		if (!this.saving) this.saving = this.drain().finally(() => this.saving = undefined);
		return this.saving;
	}

	// Advisor actions can outlive their trigger while an earlier save is in flight.
	private reconcileAdvisor() {
		const live = this.evaluation.entries;
		const reviews = { ...this.data.reviews }, tasks = { ...this.data.tasks };
		let changed = false;
		for (const id of Object.keys(reviews)) {
			if (live.some(e => e.id === id) || id in this.saved.reviews) continue;
			delete reviews[id];
			changed = true;
		}
		for (const [id, task] of Object.entries(tasks)) {
			if (!task.suggestion || id in this.saved.tasks) continue;
			const duplicate = Object.values(this.saved.tasks).some(t => t.suggestion === task.suggestion);
			const source = task.context + ':' + task.question;
			const applies = live.some(e => e.id === task.suggestion && e.type === 'suggest_task' &&
				e.reasons.some(reason => reason.inputs.includes(source)));
			if (applies && !duplicate) continue;
			tasks[id] = { ...task, suggestion: null };
			changed = true;
		}
		if (changed) {
			this.data = { ...this.data, reviews, tasks };
			this.notice = 'Ein Hinweis gilt nicht mehr. Zugehörige Bewertungen entfallen. Erfasste Pendenzen bleiben erhalten.';
		}
	}

	private async drain() {
		this.error = '';
		try {
			while (this.saved !== this.data || this.uploads.length) {
				if (this.saved === this.data) { await this.sendPhoto(); continue; }
				// Immutable records keep edits made during this request in the next batch.
				this.reconcileAdvisor();
				let batch = this.data;
				const patch = changes(this.saved, batch);
				// Re-evaluate new facts before submitting decisions made on the old ones.
				if (patch.answers || patch.objects || patch.fields || patch.sites || this.confirmations.length) {
					if (patch.reviews) {
						delete patch.reviews;
						batch = { ...batch, reviews: this.saved.reviews };
					}
					for (const id of Object.keys(patch.tasks ?? {})) {
						if (!batch.tasks[id]?.suggestion || id in this.saved.tasks) continue;
						const tasks = { ...batch.tasks };
						delete tasks[id];
						delete patch.tasks[id];
						batch = { ...batch, tasks };
					}
				}
				const confirm = [...this.confirmations];
				if (Object.keys(patch).length || confirm.length) {
					const response = await api.patch<Pick<Saved, 'revision' | 'evaluation'> & { reviews: Data['reviews'] }>(this.url, { generation: this.generation, revision: this.revision, ...patch, confirm });
					this.revision = response.revision;
					this.evaluation = response.evaluation;
					this.confirmations.splice(0, confirm.length);
					// A changed trigger invalidates its review. Keep edits made in flight.
					const reviews = { ...this.data.reviews };
					for (const key of Object.keys(batch.reviews)) {
						if (!(key in response.reviews) && reviews[key] === batch.reviews[key]) delete reviews[key];
					}
					this.saved = { ...batch, reviews: response.reviews };
					this.data = this.data === batch ? this.saved : { ...this.data, reviews };
					continue;
				}
				this.saved = batch;
			}
			this.pending = false;
			return true;
		} catch (e) {
			this.conflict = e instanceof ApiError && e.status === 409;
			this.error = errorText(e);
			return false;
		}
	}

	async compare() {
		try { this.remote = await api.get<Saved>(this.url + '?edit=true'); }
		catch (e) { this.error = errorText(e); }
	}

	differences() {
		if (!this.remote) return [];
		const local = changes(this.saved, this.data), other = changes(this.saved, this.remote.data);
		return Object.entries(local).flatMap(([group, items]) => Object.entries(items)
			.filter(([key]) => key in (other[group] ?? {}) && key !== 'position')
			.map(([key, value]) => ({ group, key, local: value, remote: other[group][key] })));
	}

	resolve(keep: boolean) {
		const latest = this.remote;
		if (!latest) return;
		if (latest.generation !== this.generation || latest.data.fields.status === 'closed') {
			if (!keep) { this.pending = false; window.location.reload(); }
			return;
		}
		if (!keep) { this.uploads = []; this.uploading = false; }
		const merged = keep ? merge(this.saved, this.data, latest.data) : latest.data;
		// Reassess any stale advisor decisions against the new facts.
		this.confirmations = [];
		this.library = latest.library;
		this.promotable = latest.promotable;
		this.data = merged;
		this.saved = latest.data;
		this.revision = latest.revision;
		this.evaluation = latest.evaluation;
		this.conflict = false;
		this.remote = null;
		void this.flush();
	}
}
