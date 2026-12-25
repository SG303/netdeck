import { EditorView } from '@codemirror/view';

const MONO = "ui-monospace, 'Cascadia Mono', Consolas, 'DejaVu Sans Mono', monospace";

// Uses the design tokens of app.css, so light and dark need no separate theme.
export const theme = EditorView.theme({
	'&': { height: '100%', color: 'var(--t1)', fontSize: '15px' },
	'&.cm-focused': { outline: 'none' },
	'.cm-scroller': { fontFamily: 'inherit', lineHeight: '1.65', overflow: 'auto' },
	// The wide left margin holds the raw heading marks of the cursor line.
	'.cm-content': {
		maxWidth: '832px',
		margin: '0 auto',
		padding: '28px 56px 40vh',
		caretColor: 'var(--accent)'
	},
	'.cm-line': { padding: '0' },
	'.cm-cursor, .cm-dropCursor': { borderLeft: '2px solid var(--accent)', marginLeft: '-1px' },
	'&.cm-focused > .cm-scroller > .cm-selectionLayer .cm-selectionBackground, .cm-selectionBackground':
		{ background: 'color-mix(in srgb, var(--accent) 28%, transparent)' },

	'.cm-dim, .cm-dim *': { color: 'var(--t3)' },
	'.cm-h': { fontWeight: '600', lineHeight: '1.3', letterSpacing: '-0.01em' },
	'.cm-h1': { fontSize: '25px', paddingBottom: '8px' },
	'.cm-h2': { fontSize: '19.5px', paddingTop: '18px', paddingBottom: '4px' },
	'.cm-h3': { fontSize: '16.5px', paddingTop: '12px', paddingBottom: '2px' },
	'.cm-h4, .cm-h5, .cm-h6': { paddingTop: '8px' },
	'.cm-h5, .cm-h6': { color: 'var(--t2)' },
	// Raw marks hang to the left of the text, so nothing moves when they appear.
	'.cm-hash, .cm-hang': {
		display: 'inline-flex',
		justifyContent: 'flex-end',
		whiteSpace: 'pre',
		textIndent: '0'
	},
	'.cm-hash': { width: '0', fontWeight: '400', lineHeight: '1' },
	'.cm-li': { paddingLeft: 'var(--w)', textIndent: 'calc(-1 * var(--w))' },
	'.cm-marker': { color: 'var(--t3)', paddingRight: '8px', boxSizing: 'border-box' },
	'.cm-check': {
		margin: '0 12px 0 0',
		verticalAlign: '-2px'
	},
	'.cm-done, .cm-done *': { color: 'var(--t3)', textDecoration: 'line-through' },
	'.cm-stamp': {
		fontSize: '12px',
		color: 'var(--t2)',
		background: 'color-mix(in srgb, var(--t1) 6%, transparent)',
		borderRadius: '5px',
		padding: '2px 6px',
		whiteSpace: 'nowrap'
	},
	'.cm-strong': { fontWeight: '650' },
	'.cm-em': { fontStyle: 'italic' },
	'.cm-strike': { textDecoration: 'line-through', color: 'var(--t2)' },
	'.cm-inline-code': {
		fontFamily: MONO,
		fontSize: '0.88em',
		background: 'color-mix(in srgb, var(--t1) 7%, transparent)',
		borderRadius: '4px',
		padding: '2px 4px'
	},
	'.cm-link': { color: 'var(--accent)' },
	'.cm-link[data-live]': { cursor: 'pointer' },
	'.cm-link[data-live]:hover': { textDecoration: 'underline' },

	'.cm-code, .cm-table': { fontFamily: MONO, fontSize: '13px', lineHeight: '1.6' },
	// Translucent, because the selection is drawn behind the text.
	'.cm-code': { background: 'color-mix(in srgb, var(--t1) 4%, transparent)', padding: '0 14px' },
	'.cm-code .cm-inline-code': { background: 'none', padding: '0' },
	'.cm-code-first': { borderRadius: '6px 6px 0 0', paddingTop: '6px' },
	'.cm-code-last': { borderRadius: '0 0 6px 6px', paddingBottom: '6px' },
	'.cm-code-first.cm-code-last': { borderRadius: '6px' },
	'.cm-info': { color: 'var(--t3)' },
	'.cm-quote': { boxShadow: 'inset 2px 0 0 var(--line-strong)', paddingLeft: '14px', color: 'var(--t2)' },
	'.cm-rule': {
		background:
			'linear-gradient(var(--line-strong), var(--line-strong)) center / 100% 1px no-repeat'
	},

	'.cm-flash': { background: 'color-mix(in srgb, var(--accent) 16%, transparent)', borderRadius: '4px' },

	'.cm-picture': {
		display: 'inline-block',
		verticalAlign: 'top',
		maxWidth: '100%',
		maxHeight: '440px',
		width: 'auto',
		height: 'auto',
		objectFit: 'contain',
		borderRadius: '6px',
		margin: '4px 0'
	},
	'.cm-missing, .cm-pending': { color: 'var(--t3)', fontStyle: 'italic' },

	// The [[ suggestion list (decision 14b).
	'.cm-tooltip.cm-tooltip-autocomplete': {
		background: 'var(--raised)',
		border: '1px solid var(--line-strong)',
		borderRadius: '8px',
		boxShadow: 'var(--shadow)',
		padding: '4px',
		fontFamily: 'inherit'
	},
	'.cm-tooltip.cm-tooltip-autocomplete > ul': {
		maxHeight: '320px',
		minWidth: '320px',
		fontFamily: "'Inter Variable', system-ui, sans-serif"
	},
	'.cm-tooltip-autocomplete > ul > li': {
		display: 'flex',
		alignItems: 'baseline',
		gap: '12px',
		padding: '6px 10px !important',
		borderRadius: '6px',
		color: 'var(--t1)',
		fontSize: '13px'
	},
	'.cm-tooltip-autocomplete > ul > li[aria-selected]': {
		background: 'var(--hover)',
		color: 'var(--t1)'
	},
	'.cm-completionLabel': { flex: '1' },
	'.cm-completionDetail': { color: 'var(--t3)', fontStyle: 'normal', fontSize: '12px' },
	'.cm-completionMatchedText': { textDecoration: 'none', fontWeight: '600' },

	'.cm-panels': { background: 'var(--surface)', color: 'var(--t2)' },
	'.cm-panels-bottom': { borderTop: '1px solid var(--line)' },
	'.cm-vim-panel': { padding: '4px 20px', minHeight: '26px', fontFamily: MONO, fontSize: '12px' },
	'.cm-vim-panel input': { color: 'var(--t1)' },
	'&.cm-focused .cm-fat-cursor, & .cm-fat-cursor': {
		background: 'color-mix(in srgb, var(--accent) 60%, transparent)',
		color: 'var(--t1) !important'
	},
	'&:not(.cm-focused) .cm-fat-cursor': {
		background: 'none',
		outline: '1px solid var(--t3)',
		color: 'transparent !important'
	}
});
