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
export type Focus = { entry: Source; text: string } & (
	| { line: null }
	| { line: number; raw: string; toggle: string; star: string; phase: string }
);

export interface Dashboard {
	counts: Counts;
	focus: Focus[];
	waiting: Source[];
	projects: (Progress & { entry: Source })[];
	stale: (Source & { days: number })[];
	recent: Pick<Source, 'id' | 'customer' | 'title' | 'modified'>[];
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
				toast(error instanceof ApiError ? error.message : 'Desk konnte nicht geladen werden.');
			}
		}
		let midnight: ReturnType<typeof setTimeout>;
		function refreshDay() {
			void load();
			const next = new Date();
			next.setHours(24, 0, 0, 0);
			midnight = setTimeout(refreshDay, next.getTime() - Date.now());
		}
		refreshDay();
		const off = subscribe(['desk.changed'], () => {
			clearTimeout(reloadTimer);
			reloadTimer = setTimeout(() => void load(), 120);
		});
		const reconnect = onReconnect(() => void load());
		return () => {
			clearTimeout(reloadTimer);
			off();
			reconnect();
			clearTimeout(midnight);
		};
	});
}
