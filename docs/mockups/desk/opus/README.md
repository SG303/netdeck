# Desk mockups: ports and daylight

- **Idea.** Two rules carry the whole set. *The place you write in is the brightest surface*, everything else steps
  back. *Every task is a port*: projects are drawn as switch faceplates with one RJ45 jack per task, grouped by phase.
  Filled = done, outline = open, yellow outline = starred, red outline = follow-up due; finished phases dim. Counts
  stay next to the ports, so state is never colour alone.
- **`dashboard-a.html`, writing first.** The daily note is a full-height page on the left; all other blocks sit in one
  quiet margin on the right. Best if Desk is mainly the Notepad++ replacement.
- **`dashboard-b.html`, time first (recommended).** Left is what was (recent, left behind), centre is today (focus above
  the daily note), right is what comes (follow-ups, projects). A date ruler runs across the top: thick ticks are days
  with a daily note, flags are follow-ups; a click opens that day.
- **`dashboard-c.html`, work first.** Focus in large type, projects as wide faceplates with every phase labelled, the
  daily note docked as a side panel. Best for days steered by projects.
- **Why B.** It answers "what now, what next, what did I forget" by position alone, keeps focus and daily note together
  in the centre and is the only variant that shows all ten recent entries without scrolling. Trade-off: the daily note
  gets about half the height; collapsing "Fokus" gives it the rest. Light theme: `dashboard-b-light.html`.
- **Other screens.** `notes.html` (filters, list, open search; Esc closes the results), `tasks.html`, `editor.html`
  (scroll down for the conflict, deleted and Vim insert states). Blocks collapse, checkboxes and Alt+Q work.
- **To decide.** The date ruler in B and the phase overview in the editor panel go slightly beyond spec #25. The spec
  gives Desk Alt+5, but Bestandesaufnahme already uses it, so these mockups use Alt+6.
