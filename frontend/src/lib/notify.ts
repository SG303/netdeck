// Optional sound and browser notification per session (off by default).
import { tr } from '#lib/i18n/index.svelte.ts';
import type { Session } from './types';

let audio: AudioContext | null = null;

export function beep(times = 1): void {
	try {
		audio ??= new AudioContext();
		const ctx = audio;
		for (let i = 0; i < times; i++) {
			const start = ctx.currentTime + i * 0.18;
			const osc = ctx.createOscillator();
			const gain = ctx.createGain();
			osc.frequency.value = 880;
			gain.gain.setValueAtTime(0.0001, start);
			gain.gain.exponentialRampToValueAtTime(0.2, start + 0.01);
			gain.gain.exponentialRampToValueAtTime(0.0001, start + 0.14);
			osc.connect(gain).connect(ctx.destination);
			osc.start(start);
			osc.stop(start + 0.15);
		}
	} catch {
		// no audio available
	}
}

export async function requestNotificationPermission(): Promise<boolean> {
	if (!('Notification' in window)) return false;
	if (Notification.permission === 'granted') return true;
	if (Notification.permission === 'denied') return false;
	return (await Notification.requestPermission()) === 'granted';
}

export function notifyBack(session: Pick<Session, 'id' | 'name' | 'sound' | 'notify'>, names: string[], allBack: boolean): void {
	if (session.sound) beep(allBack ? 3 : 1);
	if (!session.notify || !('Notification' in window) || Notification.permission !== 'granted') return;
	const title = allBack ? tr.ping.allBack(session.name) : tr.ping.back(session.name);
	const body = allBack
		? tr.ping.allDevicesThatWereReachable
		: names.slice(0, 5).join(', ') + (names.length > 5 ? tr.ping.andMore(names.length - 5) : '');
	const n = new Notification(title, { body, tag: `netdeck-${session.id}`, icon: '/icons/icon-192.png' });
	n.onclick = () => {
		window.focus();
		window.location.assign(`/m/ping/${session.id}`);
	};
}
