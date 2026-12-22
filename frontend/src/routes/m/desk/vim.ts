// Vim mode, loaded only when it is switched on in the Desk settings.
import { Vim, vim } from '@replit/codemirror-vim';

// Ctrl+V pastes in every Vim mode (also images); Ctrl+Q still selects a block.
// The default entry has no context, which only an explicit undefined matches.
Vim.unmap('<C-v>', undefined as unknown as string);
// jj leaves insert mode, a common and more ergonomic alternative to Escape.
Vim.map('jj', '<Esc>', 'insert');

export const vimMode = () => vim({ status: true });
