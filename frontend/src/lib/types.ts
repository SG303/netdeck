export interface ModuleInfo {
	id: string;
	name: string;
	description: string;
	icon: string;
	kind: 'native' | 'embedded';
	path: string;
}

export type SessionStatus = 'prep' | 'running' | 'closed';
export type TargetState = 'pending' | 'up' | 'down';

export interface Counts {
	missing: number;
	back: number;
	before: number;
	open: number;
	prep_up: number;
	prep_down: number;
	prep_open: number;
	targets: number;
	gaps: number;
	gap_seconds: number;
}

export interface Session {
	id: number;
	name: string;
	customer: string;
	status: SessionStatus;
	interval_s: number;
	timeout_ms: number;
	created_at: string;
	baseline_at: string | null;
	closed_at: string | null;
	exported_at: string | null;
	last_measurement: string | null;
	sound: boolean;
	notify: boolean;
	rounds: number;
	rounds_needed: number;
}

export interface SessionSummary extends Session {
	counts: Counts;
}

export interface Summary {
	active_targets: number;
	max_active_targets: number;
	max_targets_per_session: number;
	sessions: SessionSummary[];
}

export interface Target {
	id: number;
	name: string;
	address: string;
	port: number | null;
	method: string;
	resolved_ip: string | null;
	state: TargetState;
	state_since: string | null;
	baseline_state: TargetState | null;
	baseline_at: string | null;
	is_new: boolean;
	group: string;
	down_since: string | null;
	back_since: string | null;
	downtime_s: number;
	outages: number;
	runtime: {
		rtt_ms: number | null;
		misses: number;
		probes: number;
		replies: number;
		resolve_error: string;
	} | null;
}

export interface Gap {
	start: string;
	end: string;
	reason: string;
	seconds: number;
}

export interface PingEvent {
	id: number;
	kind: 'state' | 'gap' | 'baseline' | 'closed' | 'added';
	ts: string;
	end_ts: string | null;
	target_id: number | null;
	old_state: TargetState | null;
	new_state: TargetState | null;
	detail: string;
}

export interface SessionDetail {
	session: Session;
	counts: Counts;
	targets: Target[];
	gaps: Gap[];
	events: PingEvent[];
	timeline: { baseline_up: number; points: [string, number][]; end: string };
}

export interface ParseRow {
	line: number;
	status: 'ok' | 'range' | 'invalid' | 'duplicate';
	message: string;
	address: string;
	name: string;
	method: string;
	count: number;
}

export interface ParsePreview {
	rows: ParseRow[];
	ready: number;
	invalid: number;
	duplicates: number;
}

export interface BackupInfo {
	incomplete: boolean;
	/** Safety copy of a database that was already damaged */
	damaged: boolean;
	/** False for copies of versions that did not check them */
	checked: boolean;
	name: string;
	created_at: string;
	/** daily | migration | manual | restore */
	kind: string;
	note: string;
	size: number;
}

export interface SystemInfo {
	version: string;
	data_dir: string;
	data_dir_display: string;
	log_file: string;
	platform: string;
	dev: boolean;
	autostart: { supported: boolean; enabled: boolean };
	agent: { enabled: boolean; write: boolean; url: string };
	backup: {
		last: BackupInfo | null;
		keep: number;
		second_location: string;
		/** The last failure, null once a backup worked again */
		failed: { at: string; kind: string; message: string } | null;
		/** State of the second location, null before the first copy; message is set after a failure */
		second: { copied_at: string | null; failed_at: string | null; message: string } | null;
	};
}
