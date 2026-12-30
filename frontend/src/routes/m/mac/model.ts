import { tr } from '#lib/i18n/index.svelte.ts';
import type { Brand } from '#lib/brand.ts';
export type { Brand } from '#lib/brand.ts';
export const base = '/api/m/mac';
export const states = { get prep() { return tr.common.preparation; }, get active() { return tr.mac.inMigration; }, get closed() { return tr.common.closed; } };
export const formats: Record<string, string> = {
	get auto() { return tr.common.automatic; }, list: 'MAC-Liste', get ios() { return tr.mac.ciscoIosIosXe; }, get nxos() { return tr.mac.ciscoNxOs; },
	get vrp() { return tr.mac.huaweiVrp; }, get exos() { return tr.mac.extremeExos; }, get voss() { return tr.mac.extremeVoss; }, procurve: 'HP ProCurve / AOS-S',
	get cx() { return tr.mac.arubaAosCx; }, comware: 'HPE Comware', get columns() { return tr.mac.customColumns; }
};

export type Capture = {
	raw: string; format: string; arp: string; lldp: string; time: string; columns: number[];
	excluded: string[]; exclude_static: boolean; accepted: boolean; version?: number; status?: string;
	discarded?: boolean;
};
export type Device = { name: string; after: boolean; peer: string; stage: string; captures: Capture[] };
export type Review = { evidence?: string; state: string; note: string; comment: string };
export type Plan = {
	name: string; customer: string; day: string; notes: string; brand: Brand;
	switches: Device[]; active: string[]; vlans: Record<string,string>; ports: Record<string,string>;
	reviews: Record<string, Review>;
};
export type Row = {
	key: string; evidence: string; changed: boolean; mac: string; switches?: string[]; vendor: string; ips: string[]; old: string; expected: string;
	port: string; now: string; history: string; first: string; last: string; lastBefore: string;
	status: string; cumulative: string; state: string; comment: string;
};
export type Report = {
	rows: Row[]; warnings: string[]; unresolved: number; counts: Record<string,number>;
	history: { switch?: number; capture?: number; discarded?: boolean;
		name: string; after: boolean; stage: string; time: string; current: boolean;
		format: string; count: number; status: string; skipped: number; excluded: string }[];
};
export type Summary = Pick<Plan, 'name' | 'customer' | 'day'> & { id: number; status: keyof typeof states };
export type Saved = { id: number; revision: number; status: keyof typeof states; plan: Plan; report: Report };
export type Preview = {
	format: string; status: string; duplicates: number; problems: string[]; skipped: string[];
	warnings: string[]; entries: [string,string,string,string][];
	ports: {port: string; macs: number; vlans: number; reasons: string[]; suggest: boolean}[];
};
export function emptyPlan(): Plan {
	return {
		name: '', customer: '', day: new Date().toLocaleDateString('sv-SE'), notes: '',
		brand: { company: '', technician: '', footer: '', logo: '' },
		switches: [], active: [], vlans: {}, ports: {}, reviews: {}
	};
}
/** The latest capture that still counts. */
export function latest(device: Device) {
	return device.captures.filter(c => !c.discarded).at(-1);
}
export function errorText(error: unknown) {
	return error instanceof Error ? error.message : tr.mac.actionFailed;
}
