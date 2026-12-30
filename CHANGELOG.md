# Changelog

All notable changes to this project are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.20.0] - 2026-12-30

### Added

- netdeck speaks English: choose **Sprache** under **Einstellungen**. Open notes, sketches,
  imports and dialogs keep what you have entered, also in other tabs. Existing installations
  stay German; new ones follow the browser. Question library, customer reports and the
  entries in the start menu stay German, and your content stays as you wrote it.
- Errors of the API have a `code` next to their German text, and AI agents see it at the end
  of an error. All tools work as before.

### Fixed

- **Bedarf je Rack** no longer breaks words in the middle; a table without enough room scrolls.
- Counts use the singular for one, for example “1 Rack”.

## [0.19.0] - 2026-12-30

### Changed

- New look, shared with my other apps: warm graphite, JetBrains Mono, small titles and blue only
  as a signal. The main button is black or white, a blue bar marks what is selected, and grey
  text is easier to read. The bandwidth calculator has the same look.
- netdeck asks in its own dialogs before it discards changes or closes a migration.
- At half the width of a screen all names and buttons stay visible: devices and sessions take
  two lines, the advisor of an assessment moves below the questions, and the sidebar shows
  icons up to 820 px.
- The ping monitor shows the resolved address only for targets given by name.
- The default width of the sidebar is 248 px. A width you have chosen stays.

### Fixed

- Going from one ping session to another shows the new one at once and closes open dialogs.
  Before, a dialog could stay open and then act on the other session.
- The question before deleting a note or sketch closes when it is changed elsewhere in that
  moment.
- A theme that differs from the system no longer flashes in the other one while netdeck loads.
- A link at the start of every page leads keyboard users past the navigation.

## [0.18.0] - 2026-12-30

### Added

- **Einstellungen** shows when a backup or the copy to the second location failed and why,
  and when the second location got its last copy. The start page points to it.
- **Darf schreiben** under **KI-Agenten**: a new key for AI agents only reads until you allow
  it to write. A key from an earlier version keeps its right to write.
- README section on who can reach your data without a login.

### Changed

- Every backup is checked right after it was made. A damaged one does not count.
- netdeck keeps the last 14 daily backups and, separately, the last 14 others. Before, backups
  made by hand pushed out the daily ones. No existing backup is lost with the update. The
  backup folders can grow to twice the number of files.
- netdeck does not start with data that a newer version has changed and names the version it
  needs. Backups of a newer version are refused before anything is changed.
- Development mode (`--dev`) needs `--data-dir` with a directory other than the normal one, so
  that customer data is never open to the network by accident.

### Fixed

- **Jetzt sichern** reported success although the copy to the second location had failed.
- `/api/health` answers 503 when the database does not respond.
- The security headers are part of every answer, also of redirects and errors.
- On Linux, other accounts on the machine could read the data directory.

## [0.17.1] - 2026-12-29

### Changed

- Maintenance release with dependency updates: built and tested with FastAPI 0.168.3,
  Uvicorn 0.58.0, Svelte 5.63.0 and SvelteKit 3.5.3.
- GitHub releases show the notes from this changelog instead of a list of pull requests.

### Fixed

- **Skizzen**: restoring an earlier state locks the canvas, title and customer until that state
  is shown. Input made in that moment was overwritten without notice.

## [0.17.0] - 2026-12-25

### Added

- **Skizzen**: save or reset the drawing style for new elements in the editor and in sketches
  created or extended by agents.

### Fixed

- `sketch_image` supplies valid PNG images to AI agents and can render fresh simple topologies
  before they have been opened in the browser.

## [0.16.0] - 2026-12-25

### Added

- **Skizzen**: draw designs and problems with a bundled [Excalidraw](https://github.com/excalidraw/excalidraw),
  fully offline (Alt+7). Sketches save themselves and appear as pictures in an overview with a
  search for title, customer and the text inside a drawing.
- Paste screenshots up to 10 MB into a sketch, use the bundled network icons and collect your
  own shapes in the library.
- **Ältere Stände** keeps the last 10 states of a sketch and brings one back; that can be undone.
- Export a sketch as PNG, SVG or `.excalidraw` and import `.excalidraw` files.
- If a sketch was changed in another window, unsaved changes are kept as a copy.
- Sketches in Desk notes, task notes and daily notes: **Skizze** in the header draws a new one on
  top of the note or inserts an existing one, and `[[` suggests sketches too. The note always
  shows the current state; a click opens the drawing.
- A sketch lists the notes that show it, and deleting it names them. The Desk export says how
  many sketches are only linked.
- AI agents can read, draw and change sketches. They describe devices and links, netdeck
  arranges them and leaves everything you placed where it is. The state before every change by
  an agent stays under **Ältere Stände**.

## [0.15.0] - 2026-12-25

### Added

- New site assessment questions cover device access for the survey, internet and WAN
  connections, constraints on drilling such as asbestos, fire alarm, emergency call and lift
  systems on the network, naming rules and who runs the network today.

### Changed

- The question library for site assessments is reviewed and shorter. 38 duplicate or
  low-value questions are gone, long questions and wide tables are trimmed, and 13 questions
  are no longer mandatory. Existing assessments keep their questions.
- Interview templates leave out questions that a rule asks anyway. Site access requirements,
  tolerable downtime and response times moved to the customer meeting.

### Fixed

- Port calculations by measured use now include rarely used ports that must stay in
  service. The PoE reserve from the questions counts, and sizing by outlets asks for
  sockets, so a double outlet needs two ports. This can change open assessments that use
  these answers.
- Support dates cover switches and access points, and the required UPS runtime is asked
  even when no UPS exists yet.
- The migration questions keep the work window and the tolerable outage apart.
- Library updates keep personal templates, rules and questions usable when a standard
  question they refer to was removed or changed.
- Answers from shortened tables can be reused when their columns still exist.

## [0.14.0] - 2026-12-25

### Added

- Alt+A in a Desk note turns the current line or all selected lines into tasks, so
  `- [ ]` no longer has to be typed. Pressed on tasks, it removes the checkboxes.

## [0.13.1] - 2026-12-25

### Changed

- Projects on the Desk dashboard and in Tasks name their own progress **Plan** and also
  show how many tasks are still open in related notes. On the dashboard that number opens them.

### Fixed

- Alt+Z on a task or list item writes the time after the checkbox or list marker, so the
  task stays in Tasks and in the focus. A line that links a task note stays unchanged.
- Going back to the notes list or to Tasks restores search, filters, scroll position and the
  opened entry, also when the note still had unsaved text. Notes opened from the list have
  **Zurück zu Notizen**.
- Task titles stay readable and buttons no longer cover the navigation in narrow windows.
- The hint about hidden planned tasks of a project includes its related notes.

## [0.13.0] - 2026-12-25

### Added

- Any Desk task can have a date, not only task notes. A right click on a task (or ⋯)
  sets it: tomorrow, next Monday, in 3 working days, in 2 weeks or from a calendar.
  Until that day the task is hidden, then it appears under **Fällig**. Tasks with a
  star always stay visible. In a note the date is written as `⏳ 2026-12-29` at the
  end of the line.
- The same menu completes, stars, edits, moves, copies, opens and deletes a task or turns
  it into a task note. Moving and deleting take the lines nested under a task along.
- **Rückgängig** takes back completing, editing, moving and deleting a task and changing
  its date.

### Changed

- The Desk **Übersicht** lists every task once: **Fällig**, **Fokus**, **Liegengeblieben**
  and, folded, **Weitere offene**. Planned tasks, done tasks and recently edited notes
  show up on request through **Einblenden**.
- **Liegengeblieben** now looks at single tasks instead of whole notes, including daily
  notes: every open task without a date that has not changed for 14 days.
- **Nachfassen** in the Tasks view is now **Mit Datum** and lists all tasks with a date.

## [0.12.1] - 2026-12-25

### Changed

- Ping Excel exports use streaming mode off the event loop so large sessions export
  much faster without pausing monitoring; the ping worker pool is released when no
  sessions are running.
- Desk dashboard, tasks and note list skip unnecessary body scans and keep large
  lists lighter in the browser.
- MAC comparison caches parsed captures, shares Excel cell styles and uses the fast
  JSON path for print previews.

## [0.12.0] - 2026-12-24

### Added

- **Einstellungen → KI-Agenten** gives AI agents on the same computer access to
  netdeck through MCP, for example GitHub Copilot in T3 Code. Agents can read all
  modules and write in Desk, Ping-Monitor and MAC-Abgleich. They have no tools to
  delete records. Access is off by default and needs a key.

## [0.11.0] - 2026-12-22

### Added

- The right column of the Desk dashboard switches between **Übersicht** and
  **Alle Tasks**, with the same tasks and filters as **Alle** in the Tasks view.
- Drag the line between the dashboard columns to resize them. netdeck remembers
  the width; a double click resets it.

### Changed

- Task and note filters fit on one compact line. **Einblenden** (slider icon) shows done
  tasks and closed notes. Desk checkboxes are smaller and look the same in lists
  and notes.
- Desk comes first after Start and opens with Alt+2. Ping-Monitor, Bandbreitenrechner,
  MAC-Abgleich and Bestandesaufnahme move back one place to Alt+3 through Alt+6.

### Fixed

- The customer filter in Tasks keeps listing all customers once one is chosen.

## [0.10.0] - 2026-12-22

### Added

- **Einstellungen → Desk** offers Markdown ZIP import and export with images.
  Preview conflicts and conversion warnings before adding entries.
  Existing notes stay unchanged.
- Alt+Z inserts or updates the current line’s time in all Desk note editors.
- Desk opens on a dashboard with daily notes, project progress, focused tasks,
  follow-ups, stale work and recent notes. Alt+Q opens today’s note. Start shows
  task counts and `netdeck setup` adds a daily note launcher on Windows and Linux.

## [0.9.1] - 2026-12-22

### Changed

- netdeck answers small requests without a delay of about 40 ms (seen on Linux).
- The ping overview, note list, task view, MAC comparison and site assessments
  load and save faster with large amounts of data.
- Checking off a task loads the list once instead of twice.
- netdeck starts faster and uses less memory: Excel, image and Vim support load
  on first use.

## [0.9.0] - 2026-12-22

### Changed

- Desk lists standalone tasks in compact rows and groups project tasks in collapsible sections under **Alle**.
- Desk uses matching neutral header buttons. Alt+N opens a new note and Alt+T opens the new task dialog.

## [0.8.0] - 2026-12-21

### Added

- MAC comparison: view saved captures with their raw data, discard or restore
  them and correct one as a new capture; remove switches without captures.
- MAC comparison: "Vergleich MAC-Adressen erfassen" on an old switch creates its replacement
  and opens the capture directly.
- MAC comparison: filter the results by one or more switches.

### Changed

- MAC comparison: the first Nachher capture of a stage starts its evaluation.
  Stage fields only appear for migrations split into stages.

## [0.7.0] - 2026-12-19

### Added

- Desk tasks: checkbox lines become tasks with phases and stars, a Tasks view
  with selection panel, Fokus, follow-ups and project progress, task notes
  with Alt+N, waiting and follow-up dates, promotion of a line to a task note,
  "+ Task" per phase and jumping from a task to its line (#25, stage 2).
- Desk notes: Markdown notes with live preview, customer, ticket and project
  fields, project membership, `[[` links, pasted screenshots, full-text search
  for network terms, autosave with conflict handling across tabs and an
  optional Vim mode (#25, stage 1).

## [0.6.0] - 2026-12-17

### Added

- Review assessment gaps and planning readiness, freeze completed versions
  and reopen work without changing earlier reports. Print customer reports
  and request lists to PDF, copy chapters and export customer or internal
  Excel files. Share optional branding with MAC comparison (#22, stage 5).
- Customize assessment templates, questions, rules and guidance, test them
  with sample answers and exchange personal definitions as JSON. Add questions
  during interviews and selectively reuse earlier assessments with explicit
  confirmation of copied facts (#22, stage 4).
- Capture site hierarchies, grouped equipment, links and optimized photos.
  Check rack capacity, shared paths and license quantities, inspect the
  calculation basis and record justified corrections (#22, stage 3).
  Backups package images outside the writer lock and restore database
  and module files together.
- Explain automatic follow-up questions in the offline assessment advisor.
  Review conflicts, approve topic expansions, link switches to racks and
  uplinks, track missing documents and manage follow-up tasks (#22, stage 2).
- Capture LAN, WLAN and NAC requirements in Bestandesaufnahme with adjustable
  templates, site overrides, simple inventory objects, notes, progress and
  automatic local saving with conflict detection (#22, stage 1).
- Review the draft LAN, WLAN and NAC library offline with 15 short interview
  agendas, expandable technical checklists and a rule simulator for cloud
  migrations, power requirements and other dependencies (#22).

### Fixed

- Render catalog entries as text in the offline preview. Reduce repeated
  catalog work and let writes continue during assessment and photo reads.
  Hide the promotion button after saving a question to the library and
  allow an object and its photos to be removed together (#23).
- Keep copied site facts pending until confirmed, recover from obsolete
  advisor actions and concurrent edits, and guard photo backups and stale
  tabs across restores. Preserve library customizations during updates.
  Correct assessment deletions, uplink counts and PoE checks, including
  single supply failure. Clarify customer disclosures and request exclusions
  and include answer origins in internal workbooks. Mark incomplete safety
  copies when restoring older archives and reset task approval after a
  deadline change (#22).

## [0.5.0] - 2026-12-14

### Added

- Compare pasted MAC tables or address lists offline, track staged switch
  migrations, review VLAN and port changes, send selected ARP addresses to
  the Ping Monitor and export customer reports to Excel or PDF (#16).
  The interface and reports refer to pasted MAC data as captures.

## [0.4.0] - 2026-12-14

### Changed

- Embed the updated German bandwidth calculator with the selected theme,
  switch port diagrams and per-client demand bars. The separate window
  keeps the standalone English interface.
- Use the icon sidebar on narrow screens while viewing the calculator.

## [0.3.0] - 2026-12-14

### Added

- Linux support: `netdeck setup` creates an app menu entry and optional autostart
  (XDG desktop entries), the autostart switch and "open data folder" work in
  **Einstellungen**, and the README describes the install on Linux and NixOS.

### Changed

- UI texts no longer assume Windows ("Beim Anmelden starten", "Systemmeldung").

## [0.2.1] - 2026-12-10

### Changed

- New app icon: a tool case with a stepped cable path, used for the browser tab, PWA,
  Start menu shortcut, sidebar and offline page.
- PWA description now covers the whole toolkit instead of migrations only.

## [0.2.0] - 2026-12-10

### Added

- `netdeck update` installs the latest release from GitHub after checking it
  against `SHA256SUMS`, then starts netdeck again; `netdeck stop` stops the
  running server cleanly.

### Fixed

- The ping monitor now writes the last heartbeat when netdeck stops, so the
  gap after a restart starts at the right time.

## [0.1.0] - 2026-12-10

### Added

- Platform: local web app on `http://localhost:47800` (loopback only) with a
  start page, settings with backups and restore, light and dark theme,
  resizable sidebar, keyboard shortcuts and installable PWA with an offline page.
- `netdeck setup` for the Start menu entry and optional autostart on Windows;
  the launcher starts the server in the background and keeps a single instance.
- Automatic backups (daily and before database migrations, last 14 kept,
  optional second folder, OneDrive folders rejected) and `netdeck restore`.
- Ping monitor for migrations: import targets by paste (ranges, networks up to
  /22), CSV or sshawk JSON; ICMP through the Windows ICMP API or TCP connect;
  baseline with the groups "Fehlt noch", "Wieder da" and "Schon vorher nicht
  erreichbar"; monitoring gaps after restarts and sleep; sound and browser
  notifications; Excel protocol.
- Bandwidth calculator embedded unchanged from a pinned commit.
- CI on Windows and Ubuntu with end-to-end tests, Dependabot, and a release
  workflow with a Windows smoke test.

[Unreleased]: https://github.com/SG303/netdeck/compare/v0.20.0...HEAD
[0.20.0]: https://github.com/SG303/netdeck/compare/v0.19.0...v0.20.0
[0.19.0]: https://github.com/SG303/netdeck/compare/v0.18.0...v0.19.0
[0.18.0]: https://github.com/SG303/netdeck/compare/v0.17.1...v0.18.0
[0.17.1]: https://github.com/SG303/netdeck/compare/v0.17.0...v0.17.1
[0.17.0]: https://github.com/SG303/netdeck/compare/v0.16.0...v0.17.0
[0.16.0]: https://github.com/SG303/netdeck/compare/v0.15.0...v0.16.0
[0.15.0]: https://github.com/SG303/netdeck/compare/v0.14.0...v0.15.0
[0.14.0]: https://github.com/SG303/netdeck/compare/v0.13.1...v0.14.0
[0.13.1]: https://github.com/SG303/netdeck/compare/v0.13.0...v0.13.1
[0.13.0]: https://github.com/SG303/netdeck/compare/v0.12.1...v0.13.0
[0.12.1]: https://github.com/SG303/netdeck/compare/v0.12.0...v0.12.1
[0.12.0]: https://github.com/SG303/netdeck/compare/v0.11.0...v0.12.0
[0.11.0]: https://github.com/SG303/netdeck/compare/v0.10.0...v0.11.0
[0.10.0]: https://github.com/SG303/netdeck/compare/v0.9.1...v0.10.0
[0.9.1]: https://github.com/SG303/netdeck/compare/v0.9.0...v0.9.1
[0.9.0]: https://github.com/SG303/netdeck/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/SG303/netdeck/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/SG303/netdeck/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/SG303/netdeck/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/SG303/netdeck/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/SG303/netdeck/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/SG303/netdeck/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/SG303/netdeck/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/SG303/netdeck/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/SG303/netdeck/releases/tag/v0.1.0
