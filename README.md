<p align="center"><img src="frontend/static/icons/icon.svg" alt="netdeck logo" width="160"></p>
<h1 align="center">netdeck</h1>
<p align="center"><b>A local cockpit for network engineering: migrations, presales and documentation in one place</b></p>

![netdeck ping monitor during a switch migration (demo data)](assets/screenshot.png)

<p align="center"><sub>The user interface is in German and English.</sub></p>

> [!NOTE]
> Personal project, built with AI coding agents under my supervision. Review the code carefully before you use it.

## Table of Contents

- [What it does](#what-it-does)
- [Install and update](#install-and-update)
- [Data, backups and logs](#data-backups-and-logs)
- [No login: who can reach your data](#no-login-who-can-reach-your-data)
- [Ping monitor](#ping-monitor)
- [MAC comparison](#mac-comparison)
- [Site assessments](#site-assessments)
- [Desk notes and tasks](#desk-notes-and-tasks)
- [Sketches](#sketches)
- [AI agents](#ai-agents)
- [Development](#development)
- [Status](#status)
- [License](#license)

## What it does

A personal cockpit for network engineering work: a local web app on a Windows or Linux laptop
that bundles tools for migrations, presales and documentation in one place. It runs
offline, listens on localhost only and keeps customer data on the laptop.

- **Platform**: start page with open sessions and tools, settings with backups and
  restore, German or English, installable as a PWA, app menu entry and optional autostart on Windows
  and Linux.
- **Ping monitor** for migrations: capture which devices are reachable before a
  change, then see live which ones are still missing, which are back (and since
  when), and export the result as an Excel protocol.
- **Bandwidth calculator**: the existing
  [network-bandwidth-calculator](https://github.com/SG303/network-bandwidth-calculator),
  embedded from a pinned commit. It uses the language and
  theme of netdeck. In narrow windows (up to 820 px) the sidebar switches to icons.
  Opening the calculator in a separate window uses the English interface.
- **MAC comparison** for switch replacements. Compare pasted tables on the spot
  or keep a staged migration with reviewed findings and Excel and PDF reports.
- **Site assessments** for LAN, WLAN and NAC projects. Prepare an interview,
  record equipment, connections and photos, check capacity and review
  outstanding requirements, rule-based findings and follow-up tasks. Build
  personal templates and reuse selected facts from earlier assessments.
  Review planning readiness, save versions and export customer reports,
  Excel workbooks and outstanding requests.
- **Desk** for notes and tasks: Markdown notes that render while you type,
  with customer, ticket and project fields, pasted screenshots, links between
  notes and a search that finds IPs, interface names and ticket ids. Checkbox
  lines are tasks; larger ones become task notes with a follow-up date. The dashboard
  brings today’s note, tasks, follow-ups and project progress together.
- **Sketches** for designs and problems: a bundled
  [Excalidraw](https://github.com/excalidraw/excalidraw) with network icons,
  automatic saving, earlier versions and a search for the text in a drawing.

Planned later: professional-services effort estimation and a redundancy risk calculator.

The architecture is described in the
[first comment of #1](https://github.com/SG303/netdeck/issues/1#issuecomment-7578442064);
the UI concept and mockups are in [docs/mockups](docs/mockups/README.md).

## Install and update

netdeck is installed as a [uv](https://docs.astral.sh/uv/) tool from a wheel on the
[GitHub releases](https://github.com/SG303/netdeck/releases) page. Installing needs
internet once; netdeck itself runs offline.

```powershell
# install uv once: https://docs.astral.sh/uv/getting-started/installation/
uv tool install --force https://github.com/SG303/netdeck/releases/download/vX.Y.Z/netdeck-X.Y.Z-py3-none-any.whl
netdeck setup            # app menu entry; asks whether to start netdeck at sign-in
```

Check the download against `SHA256SUMS` from the same release if you want to be
sure.

To update, run `netdeck update`. It asks GitHub for the latest release (the only
time netdeck goes online), shows the installed and the new version and asks
before it changes anything. It then downloads the wheel, checks it against
`SHA256SUMS`, stops netdeck, installs the new version with uv in a separate
window and starts netdeck again. Running ping sessions resume with a short gap.
Data and shortcuts stay as they are; before a database change, netdeck backs up
the data automatically. uv is used from `PATH` or, if it was installed with pip,
as `python -m uv`. netdeck 0.1.0 has no `update` command: update from it once by
hand (end `pythonw.exe` in Task Manager, then run `uv tool install --force` with
the new release URL).

### Linux

netdeck runs on any Linux distribution with a desktop that follows the freedesktop
standards (GNOME, KDE, COSMIC, Xfce and others). Install it the same way as above,
in a terminal:

```sh
# install uv once: https://docs.astral.sh/uv/getting-started/installation/
uv tool install --force https://github.com/SG303/netdeck/releases/download/vX.Y.Z/netdeck-X.Y.Z-py3-none-any.whl
netdeck setup
```

- `netdeck setup` writes `netdeck.desktop` and `netdeck-daily.desktop` under
  `~/.local/share/applications/` (app menu)
  and, with autostart, `~/.config/autostart/netdeck.desktop`. Without a desktop,
  skip it and run `netdeck` or `netdeck serve`.
- If `~/.local/bin` is not on `PATH`, run `uv tool update-shell` once.
- Ping uses unprivileged ICMP sockets, which most distributions allow
  (`net.ipv4.ping_group_range`); otherwise netdeck falls back to the system `ping`.
- **NixOS**: the Python that uv downloads needs `programs.nix-ld.enable = true;` in
  `configuration.nix`. Alternatively install with a Python from Nix
  (`uv tool install --python python3.14 ...`).
- Port 47800 lies in Linux's ephemeral port range. In rare cases an outgoing
  connection holds it for a moment and netdeck does not start; start it again.

Then open **netdeck** from the Start menu (Windows) or the app menu (Linux). It starts the server in the background
(no console window) if it is not running yet and opens `http://localhost:47800`.
In Edge or Chrome, use "Install app" to get netdeck as its own window.

| Command | What it does |
| --- | --- |
| `netdeck` | Open the app; start the server in the background first if needed |
| `netdeck open [path]` | Open a local app path such as `/m/desk?focus=daily` (default `/`) |
| `netdeck setup [--autostart \| --no-autostart]` | Create both app menu entries and, if chosen, the autostart entry |
| `netdeck serve` | Run the server in the foreground (logs to the console) |
| `netdeck stop` | Stop the running server cleanly |
| `netdeck update [--yes]` | Install the latest release from GitHub (`--yes`: do not ask) |
| `netdeck restore <file>` | Restore a backup (stop netdeck first) |

Autostart can also be switched on and off in **Einstellungen**.

## Data, backups and logs

| What | Where |
| --- | --- |
| Database and module files | `%LOCALAPPDATA%\netdeck` (Linux: `~/.local/share/netdeck`) |
| Backups | `%LOCALAPPDATA%\netdeck\backups`, optionally a second folder |
| Log file (rotating) | `%LOCALAPPDATA%\netdeck\logs\netdeck.log` |
| Stop token of the running server | `%LOCALAPPDATA%\netdeck\server.json` |
| Hash of the key for AI agents (not in backups) | `%LOCALAPPDATA%\netdeck\agent-key` |

- netdeck backs up daily while it runs and before every database migration. It keeps
  the last 14 daily backups and the last 14 others (made by hand, before a migration or
  before a restore). If the backup before a migration fails, netdeck does not start.
- Every copy is checked right after it was made; a damaged one does not count.
  **Einstellungen** shows the last failure and when the second location got its last
  copy. The start page points to it as long as something is wrong.
- A second backup folder (for example an external drive) can be set in
  **Einstellungen**. Folders synchronised by OneDrive are rejected, so customer
  data does not leave the laptop.
- Restore from **Einstellungen** or with `netdeck restore <file>`.
- An older netdeck refuses data that a newer version has changed. The log names the
  version it needs. Backups of a newer version are refused as well. This works from
  0.18.0 on; 0.17.1 and earlier do not check it, and their next backup keeps only the
  newest 14 copies of all kinds.
- The bandwidth calculator keeps its inputs in the browser's local storage; they
  are not part of netdeck backups.

## No login: who can reach your data

netdeck has no login. It answers only on the loopback addresses of the machine it runs
on, and only under `http://localhost:47800`.

| Who | Can reach the data |
| --- | --- |
| Other devices in the LAN or in a VPN such as Tailscale | No |
| Web pages in your browser | No: host name, origin and content type of every request are checked |
| Programs on this machine, including AI agents that run commands | **Yes, everything** |
| Other accounts on this machine while netdeck runs | **Yes** |
| Someone at the unlocked machine | **Yes** |

- Lock the screen and encrypt the disk. On Linux the data directory is readable only by
  you; on Windows the user profile protects it.
- Never put netdeck behind a reverse proxy, `tailscale serve`, Funnel or a port
  forwarding that others can use. For your own access from elsewhere use an SSH tunnel to
  `localhost:47800`.
- [Development mode](#development) is open to the whole network.

## Ping monitor

1. **Neue Sitzung**: paste targets, one per line as `<IP or hostname> [name] [tcp-port]`
   (ranges like `192.0.2.10-50` and networks up to `/22` work; a trailing number is the
   TCP port unless it starts with 0, so `Dock 01` stays a name), or import a CSV file
   or an sshawk JSON result. Invalid and duplicate lines are listed and only skipped
   when you confirm it. At most 1024 targets per session and 2048 monitored in total.
2. Monitoring starts at once: ICMP echo (no admin rights: the Windows ICMP API, on
   Linux unprivileged ICMP sockets or the system `ping` command) or a TCP connect when a port is given. Interval 1 s (1–60 s), timeout 1 s;
   a target is down after 3 missed replies and up on the first reply.
3. Shortly before the change, **Ausgangslage festhalten** (after three rounds).
   The view then groups targets into *Fehlt noch*, *Wieder da* and *Schon vorher
   nicht erreichbar*.
4. **Protokoll exportieren** writes an Excel file with the sheets *Übersicht*,
   *Ziele* and *Ereignisse* (local time plus UTC; all cells are text).

Sessions resume after a restart or sleep; the time without measurements is shown
as a "nicht gemessen" gap and never counted as up or down.

## MAC comparison

Open **MAC-Abgleich** from the sidebar or press Alt+5. No device access or
credentials are needed. Use only the table output you intend to share with
the local app.

- **Schnellvergleich** compares two pasted tables or lists without creating a
  record. Check the previews and select **Vergleichen**. Reset or leave the
  tool to discard the inputs. **Als Migration speichern** keeps the inputs
  and reviewed choices. Downloads and new ping sessions are separate actions.
- **Migrationen → Neue Migration** saves a project. Add the old switches under
  **Vorher**, then use **MAC-Adressen erfassen** on each. **Vergleich
  MAC-Adressen erfassen** on an old switch creates its replacement (the assigned new switch, otherwise the same
  name) and opens the capture directly. You can also add new switches or stacks
  under **Nachher** yourself and add more captures to either side. Set
  **Erfassungszeitpunkt** when pasting older tables. The default is the time of
  entry. Select **Daten speichern**. A switch without captures can be removed.
- The capture count of a switch opens its captures with the raw data. Saved
  captures are never changed: **Verwerfen** stops one from counting but keeps it
  in the history (**Wiederherstellen** undoes this), and **Korrigieren** saves an
  edited copy as a new capture and discards the original.
- The first Nachher capture starts the evaluation. **In Etappen umbauen** splits a
  migration into stages, for example per floor or night. A stage counts once its
  first Nachher capture is saved; **Etappe … zurückstellen** and **auswerten**
  switch it manually. If baseline or replacement data is incomplete,
  check the coverage warnings before drawing conclusions. Under **Projekt und
  Zuordnungen**, map VLAN IDs and optionally enter full port paths such as
  `Old/Gi1/0/1` and `New/GE1/0/2`. Without a port mapping, moves are informational.
- **Aktueller Stand** uses the latest capture per switch. **Seit Umbau**
  also shows earlier sightings. The baseline combines all original captures,
  retaining distinct MAC/VLAN pairs. An absent entry can simply have aged out.
  Seeing a MAC proves neither reachability nor successful NAC authentication.
- **Alle Switches** limits the results to entries seen on the selected switches,
  before or after. Exports always contain all entries.
- Review exceptions individually or in bulk. **Abschliessen** freezes the report
  after confirmation. **Wieder öffnen** resumes evaluation. Saved plans include
  raw imports, internal notes and capture history in the local database and backups.

### Input and reports

Paste MAC tables from Cisco IOS/IOS-XE or NX-OS, Huawei VRP, Extreme EXOS or
VOSS, HP ProCurve/ArubaOS-Switch, Aruba AOS-CX or HPE Comware. Layouts can vary
between firmware versions. Verify the detected format, issue list and recognized
rows. **Eigene Spalten** accepts one-based MAC, VLAN and port columns, with 0
for missing optional columns. Plain lists support presence checks only.
Inputs allow up to 12 million characters per MAC table, 6 million for ARP
and 1 million for LLDP.

Static client entries are included by default to retain NAC clients. Review
suggested uplinks before confirming exclusions. Later captures of the same
switch reuse the selection. Optional LLDP summaries with local port and
neighbor role on one line can provide an additional hint. Paste an IPv4 ARP
table to see associated addresses, then select rows or use all addresses to
start a ping session. Vendor names come from the registry bundled with netaddr.
Locally administered and unknown prefixes have no vendor label.

**Excel exportieren** downloads a filterable workbook. **PDF drucken** opens
the browser print dialog. Select Save as PDF and optionally include the detailed
appendix. Both reports include customer comments and omit internal notes and
raw console text. Configure optional branding under **Einstellungen** or
override the defaults for a migration. Use PNG or JPEG logos up to 1 MB and
2400 × 2400 pixels. Leave all branding fields blank for a neutral report.

## Site assessments

Open **Bestandesaufnahme** from the home page or press Alt+6. Start a project
with **Neue Aufnahme**. The 15 templates include a short first interview and
a WLAN measurement brief. **Umfang** lets you choose topics, set a depth per
topic, select current and target platforms and include or hide individual
questions. Each project keeps its original catalog even after an update.
Reducing depth hides answers while keeping them for later.

Use **Projektwerte** for shared answers. Add sites and simple inventory objects
in **Standorte & Objekte**. Select a site to record exceptions or choose
**Projektwert übernehmen** to remove an override. Choose an object to answer
its questions. Progress counts effective answers per site and existing object.
Search and filters span the assessment. Mark questions **Später** to revisit
them. The **Notizen** panel and question comments are internal.

Changes save automatically. Ctrl+S saves immediately. Alt+Down and Alt+Up
move between questions. Reopening a project restores the working position.
If another tab saved first, compare edits before keeping your changes or
loading the saved copy. Assessments are included in local backups.

### Advisor and follow-up

Rules in the project's pinned library add individual questions in their own
phase. Select **Warum?** to see which answers triggered a follow-up and jump
to a source question. Use **Fachberater** to show or hide the context panel.
Expanding a topic or increasing depth requires your approval. A site-specific
answer affects only that site. To target related equipment, select the rack
and uplink connections on the switch under **Standorte & Objekte**.

**Übersicht & Pendenzen** shows findings, missing documents, suggested tasks,
accepted tasks and open follow-up questions across the assessment. Review
conflicts and warnings, and give a reason when accepting a conflict. Changing
the relevant facts invalidates a previous review. Select **Bearbeitete
anzeigen** to revisit decisions or undo an expansion.

Edit a suggestion before accepting it or use **+ Pendenz** on any question.
Record responsibility, contact, deadline, priority and outcome. Accepted
tasks remain in the project even when their trigger disappears. The task
outcome and review reason are internal.

Inactive answers stay on disk. When a rule makes a stored answer relevant
again, confirm or change it before it counts or triggers more questions.
Restoring the depth alone restores otherwise unchanged baseline answers.

### Physical survey and capacity

Open **Infrastruktur** to add a site and its inventory. Buildings, floors,
rooms and racks are optional. Add a device directly to a rack for its values
to contribute to that rack. Record identical devices as a quantity with
per-unit properties. **Gruppe aufteilen** moves part of the quantity into
another editable group. Existing connections, photos and tasks stay with the
original. **Duplizieren** creates additional inventory and omits serial
numbers, answers, tasks, photos and external connections. Use **+ Pendenz**
on an object to track a site visit action. Before deleting an entry, review
the count of answers (including hidden ones) and tasks that will be deleted
with it. Move photos and resolve external links or child objects first.

**Planungsgrundlagen** sets growth, project margins and the counting basis
for managed devices and NAC endpoints. Each reserve starts at 20% and can
be saved as a personal default for future assessments. A rack-specific
value takes precedence. Use zero growth for a basis that already includes
the forecast. Select a rack and expand a resource to inspect its inputs or
override the result with a reason. Missing inputs stay open.

- Access ports, PoE watts and rack units use one demand source per resource.
  Add extra ports only if absent from the selected source. Endpoints sharing
  a port group use the highest physical port count in that group. Power
  demand still includes every device. Include zero watts for non-PoE devices
  and zero rack units for equipment mounted elsewhere.
- For ports, PoE and rack units, multiply the basis by the growth factor,
  then by the reserve factor. Round the final requirement up to a whole
  port, watt or rack unit. With 40 ports, 10% growth gives 44. Adding 20%
  reserve gives 52.8, so the requirement is 53 ports. For total power in
  watts and uplink counts, round demand up without either factor.
- For full PoE continuity, the advisor checks the loss of one power supply
  separately from normal operation. It subtracts the largest single-switch
  loss from the rack budget. Verify the load distribution on individual
  switches separately. For reduced operation, check critical devices against
  the remaining supply. A missing budget is an open question.
- A connection can join endpoints at different sites. Specify the optic at
  each end or enter a dash where none is required. Each optic counts once
  per connection at its end. The advisor flags matching physical paths for
  links in the same redundancy group and site. Device and cabling tables
  show each planned action under **Massnahme**. Planned removals no longer
  contribute to uplink counts, optics or shared-path findings. Switch counts
  apply until explicit uplinks are recorded, including planned removals.
- Equipment counts exclude planned removals. Choose inventory, site answers
  or manual counts for each population. Shared site answers count once.
  An explicit license model divides the selected device count by devices
  per license and rounds up. No product, price or effort is inferred.

### Photos

Use **Fotos** on the project, an object or a question. Choose the destination
before importing. Drop files, browse or paste JPEG, PNG or WebP images up to
20 MiB and 50 megapixels each. The original stays untouched. Netdeck keeps a
metadata-free, correctly oriented JPEG up to 2560 pixels on its longest edge
under `modules/survey`. Identical optimized images share one file. Captions,
order, rotation and customer approval belong to each attachment. Approval
starts off and resets when you change the caption or destination.

The browser can reuse photos from its private cache for an hour, or a year
for a completed version. Restoring a backup changes the photo URLs.
Deleting a project does not clear the browser cache.

Each full backup includes the optimized images. Deleting the last reference
releases a file locally. Existing backups retain it until they rotate out.
An interrupted restore rolls back the database and files together on startup.
Backup and restore both check the files referenced by working assessments
and completed versions. If an image is missing locally, a verified copy of
the same image in the selected archive can complete the pre-restore safety
copy. When restoring an older archive without that image, netdeck preserves
the available files and database, records missing paths in the manifest and
marks the safety copy as incomplete. Incomplete copies cannot be restored
or shown as the latest successful backup. Regular backups still require all
referenced images. The CLI checks and restores the selected archive before
migrating the restored database.

Reload stale assessment tabs after a restore, even
if the application has since restarted.

### Personal library

Open **Bibliothek** from the assessment list. Search for a template, duplicate
it and arrange its questions by dragging them or using the arrow buttons.
Edit topics, questions, answer options, priorities and guidance. A rule can
require all or any of its conditions. **Vorschau** runs the assessment rules
with test answers at one example site, without saving a project.

**Speichern** applies your changes to future assessments. **Neuerungen**
lists added, changed and removed defaults. Unedited fields follow catalog
updates. Customized retired defaults become personal entries with new IDs.
Resolve incompatible edits in the library. Personal edits take precedence until
you use **Zurücksetzen** to restore the current default. During an interview,
use **+ Eigene Frage** for a project-specific question. You can add its
definition to the library later without copying the answer or comments.

**JSON exportieren** downloads saved personal definitions and overrides.
Keep customer information out of the definitions themselves. An import
validates the file before you load it as a draft. Saving this draft replaces
the personal library. Export your current definitions first to keep a copy.

### Reusing an assessment

In **Neue Aufnahme**, select a previous assessment and choose the goals,
constraints, sites, equipment, links, photos and compatible answers to copy.
Required parent objects and connection endpoints are included automatically.
The source stays unchanged. Private notes, contacts, manual corrections and
follow-up tasks stay with the source. Copied photos start as internal again.

Review the selected facts before the first calculation. Confirm or correct
copied answers individually before they affect rules and progress. Conditional
answers appear when their triggers apply. Confirm shared defaults separately
from site overrides. Editing a comment or visibility alone leaves the fact
pending.

The [offline catalog preview](docs/survey/) is a separate single-site simulator.

### Review and completion

Open **Abschluss & Berichte** at any time. **Prüfung** separates interview
progress from planning readiness. Expand a category or a domain to see the
missing facts and conflicts. Follow a link to check the relevant question,
inventory or advisor. Accepted risks retain their reasons.

**Abschliessen** saves a read-only version. Unresolved gaps require explicit
confirmation and stay visible. **Wieder öffnen** resumes editing. The next
completion adds another version. **Versionen** lets you inspect previous
reviews and export their original data, calculations, branding and photo
appendices. Deleting an assessment deletes all its versions. The last
reference to a photo can belong to a saved version.

### Reports and customer requests

In **Projekt**, enter an optional customer summary. Review goals, constraints,
inventory labels and other customer-facing fields before sharing. The
visibility setting under **Kommentar & Angaben** overrides each question's
default. Undecided, inactive and unconfirmed answers are excluded from
customer outputs. Calculations that depend on hidden answers are withheld.
Comments, task outcomes, correction reasons and advisor findings stay internal.

- **Berichte** previews the customer document. Select chapters and an
  optional appendix of approved photos. **PDF drucken** opens the browser
  print dialog after images load. Select Save as PDF. The optional report
  branding under **Einstellungen** is shared with MAC comparison.
- Choose **Formatiert** or **Nur Text** and copy the selected chapters or a
  single chapter into an existing document. Formatted copy includes headings,
  paragraphs and tables. Neither format copies images or local image links.
- **Excel für Kunden** includes all customer tables regardless of chapter
  selection. **Interne Ausgabe** adds internal answers, notes, findings
  and tasks. New internal answer sheets include the origin of each fact.
  Workbooks contain no photos.
- **Kundenanfragen** lists outstanding customer-visible clarifications and
  document requests. When assigning a task to the customer, explicitly
  approve its description and deadline. Changing either resets approval.
  Linked questions must also be
  customer-visible. **Nicht in Kundenanfragen** in the internal review
  explains exclusions, including unanswered questions with closed tasks.
  Reopen a task and approve it if the customer still needs to respond.
  Print the request list to PDF or download it as Excel.

## Desk notes and tasks

Open **Desk** from the sidebar or press Alt+2. The dashboard shows today’s
note, active projects with progress by phase and the **Übersicht** of your
tasks. Every open task is in exactly one section:

- **Fällig**: its date is today or earlier.
- **Fokus**: it has a star. Starred tasks always stay visible.
- **Liegengeblieben**: no date and unchanged for at least 14 days, oldest first.
- **Weitere offene**: everything else, folded at first.

Tasks with a future date are hidden until that day; a line at the end says how
many. **Einblenden** (slider icon) shows them, done tasks and the ten most recently
edited notes. Each section remembers whether you collapsed it. Start shows the
open, focused and due counts.

Right-click a task, or press ⋯, to complete or star it, set its date, edit its text,
move, copy or delete it, open its note or turn it into a task note. The date can be
tomorrow, next Monday, in 3 working days, in 2 weeks or any day from the calendar.
**Verschieben nach** offers today’s daily note (the task goes to its end) and all
active notes (it goes before the first heading). Lines nested under a task move and
disappear with it. **Rückgängig** in the message at the bottom takes the change back.
Deleting a task note asks first and cannot be undone; links to it in other notes stay.

The right column switches between **Übersicht** and
**Alle Tasks** with the same tasks and filters as **Alle** in the Tasks view.
Drag the line between the columns to resize them; netdeck remembers the width
and the selected tab. A double click resets the width.

Press Alt+Q anywhere in netdeck to write in today’s **Tagesnotiz**.
In any Desk note body, Alt+Z inserts the local time at the start of the
current line or updates an existing HH:MM prefix; in tasks and list items it
goes after the checkbox or list marker. In daily notes a leading
time such as `08:15 ` appears in the margin. Use the arrows to change days.
An open editor stays on its date past midnight. Empty days take no space.
Clearing the text deletes the entry. Daily notes show up in search, in the
**Tagesnotizen** filter and, for checkboxes, in Tasks under **Ohne Kunde**.

Run `netdeck setup` to add **netdeck Tagesnotiz** to the app menu. On Windows,
open the shortcut’s Properties and set the Shortcut key if desired. No global
hotkey is assigned by default. Avoid Ctrl+Alt+letter combinations that overlap
with AltGr on Swiss keyboards.

### Notes

**Neue Notiz** (Alt+N) opens an empty
note; it is stored with the first change and then saves itself while you type
(the header shows Gespeichert, Speichert … or Nicht gespeichert). Notes are
Markdown: headings, lists, checkboxes, code, tables and links render on all
lines except the one you are editing. Paste or drop PNG, JPEG, WebP or GIF
screenshots up to 10 MB; they are stored unchanged next to the database.
Type `[[` and part of a title to link another note. Alt+A turns the current line
or all selected lines into tasks (`- [ ] `); if they already are, it removes the
checkboxes.

The **Eigenschaften** panel (Ctrl+Alt+B) holds type, customer, ticket, person
and status. Switch on **Ist Projekt** for a project note; other notes can then
pick it under **Projekt** and appear under **Zugehörige Notizen**. There are no
folders: filter the notes list by kind, type, status, customer or project, or
search. Search terms need at least three characters and also match parts of
words, so `0.2.1` finds `192.0.2.10`.

If a note changes in another tab while you edit it, a banner offers to reload
or to keep your version; nothing is overwritten silently. Under
**Einstellungen → Desk** you edit the list of types and switch on the Vim mode
(`jj` or Esc returns to normal mode). Images no longer used by any note are
removed after 24 hours; backups keep them until they rotate out.

### Tasks

Every checkbox line `- [ ] Text` in a note is a task; the heading above it is
its phase. A trailing ⭐ puts it into **Fokus**, and `⏳ 2026-12-29` before the star is its
date; the task menu writes both for you. **Alle** shows compact rows, with
project tasks grouped under collapsible project headings. Select a note for its tasks
by phase. The **Auswahl** panel on the right (Ctrl+Alt+B, ↑/↓) switches
between all tasks, Fokus, Mit Datum, the project overview and single notes.
Checkbox and star change exactly that line in the note; if the note changed
meanwhile, the change is refused and the list reloads. **+ Task** at the end of
a phase writes a new checkbox line there. Clicking a task opens its note at
that line.

Alt+T opens **Neuer Task** from anywhere, also inside the editor: title and
customer, Enter saves and you stay on the page. Such a task note has its own
text, a star and the status Offen, Wartend or Erledigt; Wartend suggests a
follow-up three working days ahead and lists the task under **Mit Datum**, due
ones first. **Als Task-Notiz anlegen** in the task menu turns a checkbox line into a
task note and leaves a link in its place, for example to collect details. In
**Projekte**, every active project shows its progress per phase. **Plan** counts the
tasks of the project note; open tasks in related notes are shown next to it.

Going back from a note to Tasks or to the notes list restores its search, filters and
position.

### Import and export

In **Einstellungen → Desk**, choose **Exportieren** to download all notes, task
notes, daily notes and referenced images as one Markdown ZIP, regardless of
filters. Review size warnings before downloading. Sketches are only linked, not
included. Use netdeck backups for full recovery, including settings.

Choose **Importieren** to preview a ZIP locally. Problems appear before the
counts. **Jetzt importieren** adds new entries only. Matching IDs or daily
dates are skipped, with conflicting content listed separately. Nothing is
overwritten. Cancel or wait an hour to discard the preview.

For prepared ZIPs from other tools, **Anleitung kopieren** copies the
[format and conversion instructions](docs/desk-format.md). Omit the Desk
marker to convert wiki links and local images. Reimporting notes without
IDs can create duplicates. Keep customer data out of cloud AI services.

## Sketches

Open **Skizzen** from the sidebar or press Alt+7. The overview shows every sketch as a
picture, newest change first. The search finds the title, the customer and the text inside
a drawing. **Neue Skizze** opens an empty sheet at once; it is stored with the first shape
and saves itself from then on. Click the title or **Kunde** in the header to change them.

- Set the drawing tools to your liking, then choose **Weitere Aktionen → Als Standard speichern**.
  This saves the font and size, stroke color, width and style, roughness, fill color and pattern,
  opacity, corners and arrowheads. Each time you open a sketch, these settings apply to new
  elements. Agents use them for additions unless you specify a different style. Existing elements
  keep their formatting. **Standard zurücksetzen** restores the built-in defaults.
- **Bibliothek** has network icons (router, switch, firewall, server and more). Select
  shapes and press **+** there to keep your own. They are part of the backup.
- Paste or drop screenshots up to 10 MB each. They are stored unchanged.
- **Ältere Stände** lists the last 10 states. netdeck keeps one whenever you go on drawing
  after reopening a sketch or after a break of 30 minutes. **Wiederherstellen** brings a
  state back and keeps the replaced one in the list.
- The export menu saves the drawing as PNG or SVG, on a light background also in the dark
  theme, or as an `.excalidraw` file. With shapes selected, the picture contains only those.
  **Importieren** in the overview turns an `.excalidraw` file into a new sketch.
- **Notizen** in the header lists the Desk notes that show the sketch.
- A second window follows your changes. If both changed the sketch, choose between the new
  version and keeping yours as a copy.
- Deleting asks first, names the notes that show the sketch and is final, including the
  earlier states. The notes then say **Skizze gelöscht**. Backups still contain the sketch
  until they are replaced.

In a Desk note, task note or daily note, **Skizze → Neu zeichnen** opens an empty sheet on top
of the note and takes over its customer. With the first shape the note gets the sketch at the
cursor, or at its end if you have not clicked into the text yet. **Zurück zur Notiz** or the
back button of the browser closes the sheet. **Bestehende wählen** and `[[` insert a sketch you
already have. The note stores only a reference and always shows the current state. To keep a
state, export a PNG and paste it as an image.

Excalidraw is adapted for offline use: Mermaid, embedded web pages, online libraries and
the 13 MB Chinese font are left out.

## AI agents

AI agents on the same computer can use netdeck through
[MCP](https://modelcontextprotocol.io/). They read all modules and write in Desk,
Ping-Monitor, MAC-Abgleich and Skizzen. Site assessments are read only. The bandwidth
calculator keeps its inputs in the browser, so agents do not see them.

1. Turn on **Einstellungen → KI-Agenten** and copy the address and the key. The key is
   shown once. **Neuer Schlüssel…** replaces it, turning access off deletes it. A new key
   only reads. Switch on **Darf schreiben** to let agents create and change records, then
   start a new thread in the agent so that it sees the additional tools. A key made with
   0.17.1 or earlier keeps its right to write.
2. Add an MCP server of type HTTP in the agent. In T3 Code, open **Settings → Tools**,
   use the name `netdeck` and the URL `http://localhost:47800/mcp`, and add the header
   `Authorization` with the copied value (`Bearer …`), marked as **Secret**.
3. Start a new thread and ask, for example: "Which tasks are open in netdeck?" or "Draw two
   firewalls in HA above a core switch with four access switches and put it into the note."

- Everything an agent reads goes to the provider of its AI model. Check whether you may
  share customer data with it.
- There are no tools to delete records. Capturing a ping baseline and closing a ping
  session cannot be undone and are marked accordingly for the agent.
- The key protects `/mcp` only. An agent that may run shell commands can reach the local
  JSON API, which has no login, and through it everything the UI can do. Have the agent
  ask before it runs commands.
- An agent reads a sketch as devices, links and texts, including lines and icons you drew by
  hand. New devices go to a free place; what you placed stays there unless you ask for a move.
  **Ältere Stände** has the state before each of its changes. `sketch_image` returns a PNG.
  Simple topologies can be rendered immediately. For sketches with freehand strokes, pasted
  images or other complex elements, open the sketch in netdeck to generate its browser preview.
- Changes in Desk, Ping-Monitor and Skizzen appear in open tabs at once. Reload an open MAC
  migration after an agent has changed it. If both sides changed a record, the second
  save is refused.
- Paste very large MAC tables in the UI instead of handing them to an agent.
- The log file lists the changes agents made, without their content.

## Development

Development happens on Linux; netdeck runs on Windows and Linux. Needs uv, Node.js (LTS) and npm.

```sh
uv sync                              # Python environment
cd frontend && npm ci && npm run build && cd ..   # UI into src/netdeck/static
uv run netdeck serve --dev --port 47810 --dev-host 192.0.2.5 --data-dir /tmp/netdeck-test
```

**Development mode** (`--dev`) is off by default. It listens on all interfaces
(`0.0.0.0`) instead of loopback, allows `--port`, and accepts the extra host names
or IPs given with `--dev-host` (repeatable), so the app can be tested from another
device. It needs `--data-dir` with a directory other than the normal one, because anyone
in the network can read and change what is in there: the host name check stops browsers,
not programs. Never use it with customer data or on an untrusted network. On Linux, port 47800 lies in the
ephemeral port range and can be briefly taken by outgoing connections; use
`--port` there.

Checks (the same as in CI):

```sh
uv run ruff check && uv run ruff format --check && uv run pytest
cd frontend
npm run check && npm run lint && npm test
npm run build && npx playwright install chromium && npm run test:e2e
```

CI also builds the wheel and smoke-tests it on Windows. Merging a new version in
`pyproject.toml` to `main` publishes that wheel as a GitHub release, with its section
of [CHANGELOG.md](CHANGELOG.md) as release notes.

## Status

Personal project, built with AI coding agents under my supervision. There is
no support and no stability guarantee; review the code carefully before you
rely on it. See [LICENSE](LICENSE) for the warranty terms.

## License

[MIT](LICENSE)

The network icons in the sketch library are the
[network topology icons](https://github.com/excalidraw/excalidraw-libraries/tree/main/libraries/dwelle)
by dwelle (MIT).
