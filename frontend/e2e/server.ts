// Starts a real netdeck server in development mode with a temporary data
// directory, so the tests exercise the same code path as the installed app.
import { spawn, type ChildProcess } from 'node:child_process';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';

export const PORT = Number(process.env.NETDECK_E2E_PORT ?? 47899);
export const BASE = `http://localhost:${PORT}`;
const ROOT = resolve(import.meta.dirname, '..', '..');

export class Server {
	readonly dataDir = mkdtempSync(join(tmpdir(), 'netdeck-e2e-'));
	private process: ChildProcess | null = null;

	async start(): Promise<void> {
		this.process = spawn(
			'uv',
			['run', '--project', ROOT, 'netdeck', 'serve', '--dev', '--port', String(PORT), '--data-dir', this.dataDir],
			{ cwd: ROOT, stdio: 'inherit' }
		);
		const deadline = Date.now() + 30_000;
		while (Date.now() < deadline) {
			try {
				const r = await fetch(`${BASE}/api/health`);
				if (r.ok) return;
			} catch {
				// not up yet
			}
			await new Promise((r) => setTimeout(r, 200));
		}
		throw new Error('netdeck did not start');
	}

	async stop(): Promise<void> {
		const proc = this.process;
		if (!proc || proc.exitCode !== null) return;
		const exited = new Promise((r) => proc.once('exit', r));
		proc.kill('SIGTERM');
		await exited;
		this.process = null;
	}
}
