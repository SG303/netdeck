# Desk mockups (issue #25)

Approved direction for the Desk module: calm and minimal, with the daily note in the centre. Static HTML at
1440 × 900 with synthetic data; edits in the pages are temporary. Designed by GPT-6.3 Astra in stage 0 and chosen
from three competing sets. These mockups are binding for stages 1–3.

| File | Shows |
| --- | --- |
| [`dashboard.html`](dashboard.html) | Dashboard: daily note beside Fokus, Nachfassen, active projects, Liegengeblieben and recent notes. Times in the daily note line up in the margin like a shift log. Light theme: [`dashboard-light.html`](dashboard-light.html). |
| [`notes.html`](notes.html) | Notes list with filters and a search for "Uplink". |
| [`editor.html`](editor.html) | The project editor shows phase progress, linked member notes and a save conflict preview. |
| [`editor-member.html`](editor-member.html) | A member note shows the project selector, a rendered link and suggestions for `[[core`. |
| [`tasks.html`](tasks.html) | The selection panel indents members under their project and supports ↑/↓ navigation and Ctrl+Alt+B to hide or show it. |
| [`tasks-projects.html`](tasks-projects.html) | Each project folds with its [member groups](tasks-projects.html#members), whose tasks follow the phases and do not affect progress. |
| [`task-new.html`](task-new.html) | Alt+N dialog: title and customer with suggestions; Enter saves and the page stays, Esc cancels. |
| [`editor-jump.html`](editor-jump.html) | Result of clicking a task (or Enter on a focused row): the note opens at that line, which is highlighted; "Zurück zu Tasks" restores selection and scroll position. |
| [`task-menu.html`](task-menu.html) | Approved in December 2026, replaces the right column of `dashboard.html`: right-click menu with dates on any task, and an Übersicht that hides planned tasks until their day and lists every task left open for 14 days. |

Interactions shown in the Tasks view: checkbox and star act in place; "+ Task" at the end of a phase opens an
inline input that appends a `- [ ] Text` line at the end of that phase in the note (Enter keeps the input open,
Esc closes it). In a member group, "+ Task" appends to that member note. A task note row opens the task note itself.
Project folding is remembered and can be toggled for one project or all at once.
