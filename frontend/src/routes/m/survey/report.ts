import { tr } from '#lib/i18n/index.svelte.ts';
import type { Brand } from '#lib/brand.ts';
import type { Photo } from './model';

export type Issue = { context: string; question: string; where: string; text: string };
export type Tables = Record<string, (string | number)[][]>;
export type Report = {
	versions: { number: number; completed: string }[];
	public: Tables;
	photos: (Pick<Photo, 'caption' | 'rotation'> & { id: string })[];
	brand: Brand;
	review: {
		total: number; done: number; required: number; answered: number;
		groups: Record<string, Issue[]>; approvals: Issue[];
		risks: { text: string; reason: string; where: string }[];
		domains: { title: string; level: string; causes: Issue[] }[];
	}
};

function escapeText(text: string | number) {
	return String(text).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('\n', '<br>');
}

// Build both formats from customer cells only. No UI controls or local image URLs.
export function clipboard(tables: Tables, title: string) {
	let html = title ? '<h1>' + escapeText(title) + '</h1>' : '';
	const text = title ? [title] : [];
	for (const [name, rows] of Object.entries(tables)) {
		text.push(name, rows.map(row => row.join('\t')).join('\n'));
		html += '<h2>' + escapeText(name) + '</h2>';
		if (name === 'Übersicht') {
			for (const [key, value] of rows.slice(1)) html += '<p><strong>' + escapeText(key) + '</strong><br>' + escapeText(value) + '</p>';
			continue;
		}
		html += '<table border="1">';
		for (const [i, row] of rows.entries()) {
			const tag = i ? 'td' : 'th';
			html += '<tr>' + row.map(cell => '<' + tag + '>' + escapeText(cell) + '</' + tag + '>').join('') + '</tr>';
		}
		html += '</table>';
	}
	return { html, text: text.join('\n\n') };
}

export async function copyReport(content: ReturnType<typeof clipboard>, formatted: boolean) {
	const formats: Record<string, string> = { 'text/plain': content.text };
	if (formatted) formats['text/html'] = content.html;
	if (navigator.clipboard?.write && typeof ClipboardItem !== 'undefined') {
		try {
			const blobs = Object.fromEntries(Object.entries(formats).map(([key, value]) => [key, new Blob([value], { type: key })]));
			await navigator.clipboard.write([new ClipboardItem(blobs)]);
			return;
		} catch { /* Try the browser copy event when clipboard permissions are restricted. */ }
	}
	// HTTP development hosts do not expose the secure Clipboard API.
	let copied = false;
	function put(e: ClipboardEvent) {
		if (!e.clipboardData) return;
		e.preventDefault();
		for (const [key, value] of Object.entries(formats)) e.clipboardData.setData(key, value);
		copied = true;
	}
	document.addEventListener('copy', put);
	try { document.execCommand('copy'); }
	finally { document.removeEventListener('copy', put); }
	if (!copied) throw Error(tr.survey.copyingIsBlockedPleaseAllow);
}
