# Desk mockups (issue #25)

Approved direction for the Desk module: calm and minimal, with the daily note in the centre. Static HTML at
1440 × 900 with synthetic data; edits in the pages are temporary. Designed by GPT-6.3 Astra in stage 0 and chosen
from three competing sets. These mockups are binding for stages 1–3.

| File | Shows |
| --- | --- |
| [`dashboard.html`](dashboard.html) | Dashboard: daily note beside Fokus, Nachfassen, active projects, Liegengeblieben and recent notes. Times in the daily note line up in the margin like a shift log. Light theme: [`dashboard-light.html`](dashboard-light.html). |
| [`notes.html`](notes.html) | Notes list with filters and a search for "Uplink". |
| [`editor.html`](editor.html) | Editor with live preview, properties panel and phase progress; the checkbox at the bottom right previews the save conflict. |
| [`tasks.html`](tasks.html) | Tasks view: tasks of the selection on the left with phases as inline headings, selection panel on the right (Alle, Fokus, Nachfassen, Projekte, customers with their notes; ↑/↓ moves). Ctrl+Alt+B or × collapses the panel, like the other right-hand panels in netdeck. |
| [`tasks-projects.html`](tasks-projects.html) | Tasks view with "Projekte" selected: one block per active project with total and per-phase progress and its open tasks. Projects collapse one by one or all at once; the state is remembered. |
| [`task-new.html`](task-new.html) | Alt+N dialog: title and customer with suggestions; Enter saves and the page stays, Esc cancels. |
| [`editor-jump.html`](editor-jump.html) | Result of clicking a task (or Enter on a focused row): the note opens at that line, which is highlighted; "Zurück zu Tasks" restores selection and scroll position. |

Interactions shown in the Tasks view: checkbox and star act in place; "+ Task" at the end of a phase opens an
inline input that appends a `- [ ] Text` line at the end of that phase in the note (Enter keeps the input open,
Esc closes it); a task note row opens the task note itself.
