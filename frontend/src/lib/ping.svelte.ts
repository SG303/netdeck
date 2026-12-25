// Shared ping monitor state for the shell: open sessions with their missing
// counts (sidebar, start page, window title, app badge) and notifications.

import { api } from './api';
import { onReconnect, subscribe } from './events.svelte';
import { notifyBack } from './notify';
import type { Summary } from './types';

let summary = $state.raw<Summary | null>(null);

export const ping = {
	get summary() {
		return summary;
	},
	set summary(value: Summary | null) {
		summary = value;
	}
};

let timer: ReturnType<typeof setTimeout> | null = null;

export async function loadSummary(): Promise<void> {
	try {
		ping.summary = await api.get<Summary>('/api/m/ping/summary');
	} catch {
		// offline: keep the last known state
	}
}

function scheduleLoad(): void {
	if (timer) return;
	timer = setTimeout(() => {
		timer = null;
		void loadSummary();
	}, 300);
}

export function openSessions() {
	return (ping.summary?.sessions ?? []).filter((s) => s.status !== 'closed');
}

export function totalMissing(): number {
	return openSessions().reduce((sum, s) => sum + (s.status === 'running' ? s.counts.missing : 0), 0);
}

interface Changed {
	session: number;
	transitions?: { target: number; name: string; old: string; state: string; baseline: string | null }[];
	back?: boolean;
	all_back?: boolean;
}

export function startPingState(): () => void {
	void loadSummary();
	const offChanged = subscribe(['ping.changed'], (data) => {
		scheduleLoad();
		const event = data as Changed;
		const session = ping.summary?.sessions.find((s) => s.id === event.session);
		if (session && event.back && (session.sound || session.notify)) {
			const names = (event.transitions ?? [])
				.filter((t) => t.old === 'down' && t.state === 'up' && t.baseline === 'up')
				.map((t) => t.name);
			notifyBack(session, names, Boolean(event.all_back));
		}
	});
	const offSessions = subscribe(['ping.sessions', 'core.restored'], scheduleLoad);
	const offReconnect = onReconnect(() => void loadSummary());
	return () => {
		offChanged();
		offSessions();
		offReconnect();
	};
}
