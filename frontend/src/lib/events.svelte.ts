// The single Server-Sent Events stream of this tab (/api/events).
// Modules subscribe to topics; they never open their own streams. After a
// reconnect, subscribers get a "reconnected" call and reload their snapshot.

type Handler = (data: unknown) => void;

// Plain collections: subscriptions are not reactive UI state.
// eslint-disable-next-line svelte/prefer-svelte-reactivity
const handlers = new Map<string, Set<Handler>>();
// eslint-disable-next-line svelte/prefer-svelte-reactivity
const reconnectHandlers = new Set<() => void>();

export const connection = $state({ online: true, everConnected: false });

let source: EventSource | null = null;

export function connect(): void {
	if (source) return;
	source = new EventSource('/api/events');
	source.onmessage = (message: MessageEvent<string>) => {
		const { topic, data } = JSON.parse(message.data) as { topic: string; data: unknown };
		if (topic === 'hello') {
			const wasConnected = connection.everConnected;
			connection.online = true;
			connection.everConnected = true;
			if (wasConnected) reconnectHandlers.forEach((fn) => fn());
			return;
		}
		handlers.get(topic)?.forEach((fn) => fn(data));
	};
	source.onerror = () => {
		connection.online = false;
	};
}

export function subscribe(topics: string[], handler: Handler): () => void {
	for (const topic of topics) {
		// eslint-disable-next-line svelte/prefer-svelte-reactivity
		if (!handlers.has(topic)) handlers.set(topic, new Set());
		handlers.get(topic)!.add(handler);
	}
	return () => topics.forEach((topic) => handlers.get(topic)?.delete(handler));
}

export function onReconnect(handler: () => void): () => void {
	reconnectHandlers.add(handler);
	return () => reconnectHandlers.delete(handler);
}
