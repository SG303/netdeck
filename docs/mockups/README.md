# UI concept and mockups (phase 1)

Static HTML mockups of the agreed phase 1 UI (1440 × 900, open them in a
browser). They show layout, wording and visual style; they are not code to
copy. Where a mockup and the spec in
[#1](https://github.com/SG303/netdeck/issues/1) disagree, the spec and its
comments win. The GUI decisions are summarised in the spec comment on #1.

The mockups load Inter from Google Fonts for convenience. The app itself
bundles its fonts and icons and makes no external requests.

| File | Screen |
| --- | --- |
| `01-start.html` | Start: open sessions, then the tool list |
| `02-sessions.html` | Ping monitor: all sessions, grouped by state |
| `03-new-session.html` | New session with paste/CSV/sshawk import and per-row validation |
| `04-live.html` | Running session, dark theme |
| `05-live-light.html` | Running session, light theme |
| `06-live-compact.html` | Sidebar in icon mode, details panel closed, hover flyout on the ping monitor |
| `07-preparation.html` | Session before the baseline is captured |
| `08-closed-session.html` | Closed session, frozen as a report |
| `09-bandwidth-calculator.html` | Embedded bandwidth calculator (placeholder content) |
| `10-settings.html` | Settings, backups and info on one page |
| `11-offline.html` | PWA offline page when netdeck is not running |

Desk module (issue #25): approved mockups in [`desk/`](desk/README.md).

## Principles

- **Calm, dense, Linear-inspired.** No card grids (the sketch overview shows its
  previews side by side, because a drawing is found by its picture). Content sits on one inset
  surface; structure comes from grouped lists, hairlines and spacing. Colour
  is reserved for state.
- **Nothing jumps while reading.** Live updates never reorder what the user is
  looking at: new "Wieder da" entries collect behind "N neue Einträge
  anzeigen"; "Fehlt noch" is sorted by outage start, so new outages append.
  Times are shown as clock times, as in the protocol.
- **State never by colour alone.** Device state uses square LEDs with distinct
  shapes (filled red = missing, filled green = reachable, hollow = not
  reachable before, hatched = unknown/not measured) plus text. Session state
  uses round glyphs (running, preparation ring, closed check) so the two are
  never confused.
- **Nothing is dropped silently.** Import previews list problem rows first;
  the create button states exactly what happens.
- **Safe primary action.** In a session the primary button is "Protokoll
  exportieren"; "Abschliessen" lives in the ⋯ menu behind a confirmation.
- **Toasts only for finished actions.** Anything that needs attention stays
  visible in place.

## Shell and navigation

- Left sidebar with labels: Start, Ping-Monitor (open sessions listed below it
  with their missing count), Bandbreitenrechner, and Einstellungen at the
  bottom.
- The sidebar is resizable (180–360 px, double-click resets to 224 px).
  Dragging below the minimum snaps it to a 52 px icon-only mode; Ctrl+B
  toggles between both. In icon mode the ping monitor icon shows a red badge
  with the missing count, and hovering it opens a flyout with the open
  sessions.
- The right details panel in a session (status, customer, baseline, interval,
  Verlauf chart, targets, gaps, sound, notifications) can be closed with the
  header button or Ctrl+Alt+B.
- Sidebar width/mode and the details panel state are global and persist across
  restarts.
- Alt+1 … Alt+3 jump to the modules. Every view has its own URL; back works
  everywhere. A command palette is deferred until there are about five
  modules.
- The total missing count also appears in the window title and the app badge.

## Session views

- Tabs: Übersicht, Ziele, Ereignisse.
- Übersicht groups: "Fehlt noch", "Wieder da", "Schon vorher nicht
  erreichbar" (collapsed by default). Monitoring gaps appear as a hatched row
  with an explanation.
- Details panel "Verlauf": a small step chart of how many baseline-reachable
  targets are reachable over time, with gaps hatched. UI only in phase 1.
- Preparation: before the baseline, all targets are listed as "Antworten
  nicht", "Noch offen", "Antworten". "Ausgangslage festhalten" is the primary
  action and becomes active after three measurement rounds.
- Closed session: same layout, a notice that the values are frozen, no
  "Ziele hinzufügen".

## Design tokens (dark / light)

| Token | Dark | Light | Use |
| --- | --- | --- | --- |
| chrome | `#101113` | `#f4f5f7` | app background, sidebar |
| surface | `#17181b` | `#ffffff` | inset content surface |
| raised | `#1d1e22` | `#f7f8f9` | group headers, active items |
| line | `rgba(255,255,255,.075)` | `rgba(15,20,30,.08)` | hairlines |
| text 1/2/3 | `#e8e9ec` / `#9c9ea7` / `#6f727b` | `#1a1c21` / `#5d616b` / `#8a8e97` | primary, secondary, tertiary text |
| up | `#4cb782` | `#1f8a55` | reachable |
| down | `#ef5f5a` | `#d1403a` | missing, errors |
| warn | `#e0a643` | `#b45f06` | preparation, duplicates |
| accent | `#6c8cf5` | `#4166e0` | primary button, links, chart |

- Type: Inter (bundled), 13 px base, tabular numbers; 22 px page titles.
- Radii: 6 px controls, 8 px the inset surface. Icons: Lucide (bundled), 16 px,
  1.6 stroke.
- Theme follows Windows by default; Einstellungen offers System / Hell /
  Dunkel.

## Patterns for later modules

- Import panel: source tabs (paste, file, sshawk JSON), per-row validation
  preview with problem rows first, explicit confirmation of skipped rows.
- Mapping table "Alt → Neu" for ports and VLANs, including ranges.
- Result views as grouped lists with counts in the group headers and the same
  filter/display toolbar.
- Calculators: inputs on the left, live result on the right, scenarios side by
  side.

The bandwidth calculator is embedded unchanged in phase 1; aligning its look
with netdeck is planned later in its own repository.
