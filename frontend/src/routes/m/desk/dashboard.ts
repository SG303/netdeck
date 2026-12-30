import { tr } from '#lib/i18n/index.svelte.ts';
import { onMount } from 'svelte';
import { api, ApiError } from '#lib/api.ts';
import { onReconnect, subscribe } from '#lib/events.svelte.ts';
import { toast } from '#lib/toast.svelte.ts';
import type { BoardEntry, Progress } from './model';

export interface Counts {
	pending: number;
	focus: number;
	due: number;
}

type Source = Omit<BoardEntry, 'headings'>;
export type Recent = Pick<Source, 'id' | 'customer' | 'title' | 'modified'>;

/** Calls back at every local midnight; returns the function that stops it. */
export function onMidnight(callback: () => void): () => void {
	let timer: ReturnType<typeof setTimeout>;
	const wait = () => {
		const next = new Date();
		next.setHours(24, 0, 0, 0);
		timer = setTimeout(() => {
			callback();
			wait();
		}, next.getTime() - Date.now());
	};
	wait();
	return () => clearTimeout(timer);
}

export interface Dashboard {
	counts: Counts;
	projects: (Progress & { entry: Source })[];
	recent: Recent[];
}

export function watchDashboard<T extends Counts | Dashboard>(summary: boolean, receive: (data: T) => void) {
	onMount(() => {
		let sequence = 0;
		let reloadTimer: ReturnType<typeof setTimeout> | undefined;
		async function load() {
			clearTimeout(reloadTimer);
			const mine = ++sequence;
			try {
				const data = await api.get<T>(`/api/m/desk/dashboard?summary=${summary}`);
				if (mine === sequence) receive(data);
			} catch (error) {
				toast(error instanceof ApiError ? error.message : tr.desk.deskCouldNotBeLoaded);
			}
		}
		void load();
		const midnight = onMidnight(() => void load());
		const off = subscribe(['desk.changed'], () => {
			clearTimeout(reloadTimer);
			reloadTimer = setTimeout(() => void load(), 120);
		});
		const reconnect = onReconnect(() => void load());
		return () => {
			clearTimeout(reloadTimer);
			off();
			reconnect();
			midnight();
		};
	});
}
