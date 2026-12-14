<p align="center"><img src="frontend/static/icons/icon.svg" alt="netdeck logo" width="160"></p>
<h1 align="center">netdeck</h1>
<p align="center"><b>A local cockpit for network engineering: migrations, presales and documentation in one place</b></p>

![netdeck ping monitor during a switch migration (demo data)](assets/screenshot.png)

<p align="center"><sub>The user interface is in German.</sub></p>

> [!NOTE]
> Personal project, built with AI coding agents under my supervision. Review the code carefully before you use it.

## Table of Contents

- [What it does](#what-it-does)
- [Install and update](#install-and-update)
- [Data, backups and logs](#data-backups-and-logs)
- [Ping monitor](#ping-monitor)
- [MAC comparison](#mac-comparison)
- [Development](#development)
- [Status](#status)
- [License](#license)

## What it does

A personal cockpit for network engineering work: a local web app on a Windows or Linux laptop
that bundles tools for migrations, presales and documentation in one place. It runs
offline, listens on localhost only and keeps customer data on the laptop.

- **Platform**: start page with open sessions and tools, settings with backups and
  restore, installable as a PWA, app menu entry and optional autostart on Windows
  and Linux.
- **Ping monitor** for migrations: capture which devices are reachable before a
  change, then see live which ones are still missing, which are back (and since
  when), and export the result as an Excel protocol.
- **Bandwidth calculator**: the existing
  [network-bandwidth-calculator](https://github.com/SG303/network-bandwidth-calculator),
  embedded from a pinned commit. It uses German labels and the selected
  theme. On narrow screens the sidebar temporarily switches to icons.
  Opening the calculator in a separate window uses the English interface.
- **MAC comparison** for switch replacements. Compare pasted tables on the spot
  or keep a staged migration with reviewed findings and Excel and PDF reports.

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

- `netdeck setup` writes `~/.local/share/applications/netdeck.desktop` (app menu)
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
| `netdeck setup [--autostart \| --no-autostart]` | Create the app menu entry and, if chosen, the autostart entry |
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

- netdeck backs up daily while it runs and before every database migration, and
  keeps the last 14. If the backup before a migration fails, netdeck does not start.
- A second backup folder (for example an external drive) can be set in
  **Einstellungen**. Folders synchronised by OneDrive are rejected, so customer
  data does not leave the laptop.
- Restore from **Einstellungen** or with `netdeck restore <file>`.
- The bandwidth calculator keeps its inputs in the browser's local storage; they
  are not part of netdeck backups.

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

Open **MAC-Abgleich** from the sidebar or press Alt+4. No device access or
credentials are needed. Use only the table output you intend to share with
the local app.

- **Schnellvergleich** compares two pasted tables or lists without creating a
  record. Check the previews and select **Vergleichen**. Reset or leave the
  tool to discard the inputs. **Als Migration speichern** keeps the inputs
  and reviewed choices. Downloads and new ping sessions are separate actions.
- **Migrationen → Neue Migration** saves a project. Add the old switches under
  **Vorher**, then use **MAC-Daten erfassen** on each. Later add the new switches
  or stacks under **Nachher**. You can reuse names across sides and add more
  captures to either side. Set **Erfassungszeitpunkt** when pasting older
  tables. The default is the time of entry. Select **Daten speichern**.
- **Etappe … auswerten** includes that stage in the comparison across switches.
  Leave later stages pending. If baseline or replacement data is incomplete,
  check the coverage warnings before drawing conclusions. Under **Projekt und
  Zuordnungen**, map VLAN IDs and optionally enter full port paths such as
  `Old/Gi1/0/1` and `New/GE1/0/2`. Without a port mapping, moves are informational.
- **Aktueller Stand** uses the latest capture per switch. **Seit Umbau**
  also shows earlier sightings. The baseline combines all original captures,
  retaining distinct MAC/VLAN pairs. An absent entry can simply have aged out.
  Seeing a MAC proves neither reachability nor successful NAC authentication.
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

## Development

Development happens on Linux; netdeck runs on Windows and Linux. Needs uv, Node.js (LTS) and npm.

```sh
uv sync                              # Python environment
cd frontend && npm ci && npm run build && cd ..   # UI into src/netdeck/static
uv run netdeck serve --dev --port 47810 --dev-host 192.0.2.5
```

**Development mode** (`--dev`) is off by default. It listens on all interfaces
(`0.0.0.0`) instead of loopback, allows `--port`, and accepts the extra host names
or IPs given with `--dev-host` (repeatable), so the app can be tested from another
device. Never use it on an untrusted network. On Linux, port 47800 lies in the
ephemeral port range and can be briefly taken by outgoing connections; use
`--port` there.

Checks (the same as in CI):

```sh
uv run ruff check && uv run ruff format --check && uv run pytest
cd frontend
npm run check && npm run lint && npm test
npm run build && npx playwright install chromium && npm run test:e2e
```

## Status

Personal project, built with AI coding agents under my supervision. There is
no support and no stability guarantee; review the code carefully before you
rely on it. See [LICENSE](LICENSE) for the warranty terms.

## License

[MIT](LICENSE)
