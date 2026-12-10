# netdeck

Personal network-engineering cockpit: a local web app (one Python process
serving a JSON API and a bundled SvelteKit UI) that runs natively on my
Windows work laptop, listens on loopback only and works offline. Used only by
me. Public repo.

Follows the SG303 baseline v2 (`sgstack/global/AGENTS.md`,
`sgstack/baseline/tools.md`). If you cannot read those: work on a branch,
open a PR, merge only with green checks (squash); never commit secrets or
personal data; English for everything in the repo; talk to me in German.

## Commands

None yet. Setup, test, lint, build and run commands are added here with the
first code ([#1](https://github.com/SG303/netdeck/issues/1)).

## Release

Planned: bump the version in a PR and move `## [Unreleased]` in CHANGELOG.md
to the new version; after the merge, tag the merge commit on `main` with
`v<version>`. CI builds the wheel (including the built UI), smoke-tests it on
Windows and publishes the GitHub release with `SHA256SUMS`. Never move or
reuse a tag. Not set up yet.

## Conventions

- Spec and architecture: issue #1 and its first comment (the one-time
  architecture decision). Read both before working on the platform.
- Target runtime is native Windows (installed with `uv tool install`);
  development happens on Linux. Keep the code OS-neutral and the Windows CI
  green. Do not depend on systemd, journald or WSL.
- Fixed origin `http://localhost:47800`; listen on `127.0.0.1` and `::1` only.
  The PWA and its browser storage are bound to this origin, so do not change
  the port. Binding to `0.0.0.0` is allowed only in the explicit development
  mode.
- Module contract: one Python subpackage per module (manifest, routes under
  `/api/m/<id>/`, own migrations, tables prefixed with the module id) and one
  frontend route folder under `/m/<id>/`. Modules import only the core, never
  each other. The core grows only when two modules need the same thing.
- SQLite via stdlib `sqlite3`, no ORM; a single write path, short
  transactions, migrations only after a successful backup.
- Live updates use exactly one event stream per browser tab; modules never
  open their own.
- No external requests at runtime (fonts, icons, scripts are bundled); keep
  the Content Security Policy strict and free of violations.
- UI text is German with Swiss spelling ("ss", never "ß"); code, comments and
  docs are English. UI work: use the frontend-design skill and follow the
  agreed UI concept and mockups in `docs/mockups/` (start with its README).
- Never commit customer data, real device outputs, real IPs or host names;
  test fixtures must be anonymised and use documentation ranges
  (`192.0.2.0/24`, `example.com`).

## Deviations from baseline

- none
