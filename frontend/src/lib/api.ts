// Typed client for the netdeck JSON API. Every state-changing request sends
// JSON, which the server requires (together with the Origin header the browser
// adds) as protection against cross-site requests.
import { tr } from '#lib/i18n/index.svelte.ts';
import { serverText } from '#lib/i18n/messages.ts';

export class ApiError extends Error {
	constructor(
		readonly status: number,
		message: string
	) {
		super(message);
	}
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
	const init: RequestInit = { method, headers: {} };
	if (method !== 'GET') {
		init.headers = { 'Content-Type': 'application/json' };
		init.body = JSON.stringify(body ?? {});
	}
	let response: Response;
	try {
		response = await fetch(path, init);
	} catch {
		throw new ApiError(0, tr.app.netdeckDoesNotRespond);
	}
	if (!response.ok) {
		throw new ApiError(response.status, await errorText(response));
	}
	return (await response.json()) as T;
}

async function errorText(response: Response): Promise<string> {
	try {
		const data = (await response.json()) as { detail?: unknown };
		if (typeof data.detail === 'string') return serverText(data.detail);
		if (Array.isArray(data.detail)) return tr.app.invalidInput;
	} catch {
		// not JSON
	}
	return tr.app.error(response.status);
}

export const api = {
	get: <T>(path: string) => request<T>('GET', path),
	post: <T>(path: string, body?: unknown) => request<T>('POST', path, body),
	put: <T>(path: string, body?: unknown) => request<T>('PUT', path, body),
	patch: <T>(path: string, body?: unknown) => request<T>('PATCH', path, body),
	del: <T>(path: string) => request<T>('DELETE', path, {})
};

/** POST that returns a file and saves it under the name from Content-Disposition. */
export async function download(path: string, fallbackName: string, body: unknown = {}): Promise<void> {
	const response = await fetch(path, {
		method: 'POST',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify(body)
	});
	if (!response.ok) throw new ApiError(response.status, await errorText(response));
	const match = /filename="([^"]+)"/.exec(response.headers.get('content-disposition') ?? '');
	const blob = await response.blob();
	const url = URL.createObjectURL(blob);
	const a = document.createElement('a');
	a.href = url;
	a.download = match?.[1] ?? fallbackName;
	document.body.append(a);
	a.click();
	a.remove();
	setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
