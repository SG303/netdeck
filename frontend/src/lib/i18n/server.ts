import { ui } from '#lib/ui.svelte.ts';
import catalog from '../../../../src/netdeck/messages.json';

// The server answers in German. Its messages, also those inside answers and frozen reports,
// are translated here with the catalog the server takes its codes from (messages.json).

interface Message {
	code: string;
	de: string;
	en: string;
	/** A value that is itself such a message. */
	nested?: string;
}

const PLACE = /\{(\w+)\}/;
const escaped = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

// The longest fixed text first: "Ungültig: Port {port}" before "Ungültig: {reason}".
const patterns = (catalog as Message[])
	.map((message) => {
		const parts = message.de.split(PLACE);
		const fixed = parts.filter((_, i) => i % 2 === 0);
		return {
			message,
			names: parts.filter((_, i) => i % 2 === 1),
			length: fixed.join('').length,
			expression: new RegExp(`^${fixed.map(escaped).join('([^]*)')}$`)
		};
	})
	.sort((a, b) => b.length - a.length);

/** A message or fixed value of the server in the chosen language; unknown ones unchanged. */
export function serverText(text: string): string {
	if (ui.language === 'de' || !text) return text;
	for (const { message, names, expression } of patterns) {
		const found = expression.exec(text);
		if (!found) continue;
		return message.en.replace(/\{(\w+)\}/g, (_, name: string) => {
			const value = found[names.indexOf(name) + 1];
			return name === message.nested ? serverText(value) : value;
		});
	}
	return text;
}
