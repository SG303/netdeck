// Starts a real netdeck server in development mode with a temporary data
// directory, so the tests exercise the same code path as the installed app.
import { spawn, type ChildProcess } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';

export const PORT = Number(process.env.NETDECK_E2E_PORT ?? 47899);
export const BASE = `http://localhost:${PORT}`;
const ROOT = resolve(import.meta.dirname, '..', '..');

export class Server {
	private dir: string | null = null;
	private process: ChildProcess | null = null;

	// Created on first use: Playwright also loads spec files without running them.
	get dataDir(): string {
		return (this.dir ??= mkdtempSync(join(tmpdir(), 'netdeck-e2e-')));
	}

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
		if (!proc || proc.exitCode !== null || proc.signalCode !== null) return;
		const exited = new Promise((r) => proc.once('exit', r));
		proc.kill('SIGTERM');
		await exited;
		this.process = null;
	}

	// Stops the server for good and removes its data directory. Use stop() for a
	// restart, which keeps the data.
	async close(): Promise<void> {
		await this.stop();
		if (!this.dir) return;
		try {
			// Windows can hold files open for a moment after the server has exited.
			rmSync(this.dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
		} catch (error) {
			console.warn(`Could not remove ${this.dir}:`, error);
		}
	}
}
