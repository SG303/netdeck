# Changelog

All notable changes to this project are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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

[Unreleased]: https://github.com/SG303/netdeck/compare/v0.5.0...HEAD
[0.5.0]: https://github.com/SG303/netdeck/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/SG303/netdeck/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/SG303/netdeck/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/SG303/netdeck/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/SG303/netdeck/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/SG303/netdeck/releases/tag/v0.1.0
