# netdeck

Personal network-engineering cockpit: a local web app (one Python process
serving a JSON API and a bundled SvelteKit UI) that runs natively on my
Windows work laptop and on Linux desktops, listens on loopback only and works
offline. Used only by me. Public repo.

Follows the SG303 baseline v2 (`sgstack/global/AGENTS.md`,
`sgstack/baseline/tools.md`). If you cannot read those: work on a branch,
open a PR, merge only with green checks (squash); never commit secrets or
personal data; English for everything in the repo; talk to me in German.

## Layout

- `src/netdeck/`: the Python package. Core: `app.py` (FastAPI app, core API,
  static UI), `security.py` (Host/Origin checks, CSP), `db.py` (SQLite,
  migrations), `backup.py`, `events.py` (the SSE channel), `registry.py`
  (module contract and list), `lifecycle.py` (single instance, shortcuts, stop token),
  `update.py` and `update_helper.py` (`netdeck update`; the helper runs
  outside the uv tool environment, standard library only), `cli.py`. Modules in `src/netdeck/modules/<id>/`.
- `src/netdeck/agent.py`: MCP endpoint `/mcp` for AI agents, off by default,
  with a key whose hash is stored outside the database. Each module registers its tools in
  `modules/<id>/agent.py`. Tools call the JSON API in process, never the
  store directly. Do not add tools that delete records; survey tools are read
  only. Register whatever changes a record with `tools.write` or `tools.final`
  (irreversible), never with `tools.read`: a key without the right to write gets only the
  read tools. Import the MCP SDK only
  inside functions (it loads with the first request) and keep record content
  out of the log.
- `src/netdeck/modules/mac/` and `frontend/src/routes/m/mac/`: offline MAC
  comparison. Quick inputs stay transient. Saved plans use revision checks,
  append-only captures and a frozen result at closure. Both customer formats
  share an explicit field list. Keep raw imports and internal notes out of it.
  netaddr provides offline vendor data, Pillow handles report logos and the
  Playwright suite checks PDF text with the development dependency pypdf.
- `src/netdeck/modules/survey/` and `frontend/src/routes/m/survey/`: site
  assessments. The wheel bundles `docs/survey/library.json` as a package
  resource. Keep the editable checkout and wheel on this single source.
  Run `uv run python docs/survey/prepare.py` after catalog changes. Projects
  pin the complete library and use one revision per assessment. Validate
  personal definitions and overrides in `survey/personal.py`. Never export
  project records with library definitions. Keep selective copies in
  `survey/reuse.py` and scope all object and photo IDs to the project.
  Keep rule evaluation, reactivation and progress in `survey/rules.py`.
  The standalone catalog preview simulates one site. Test changes against stored
  assessments with multiple sites as well. Keep rack calculations in
  `survey/sizing.py`. Photo files are immutable and named by the SHA-256
  of their optimized content. Stage outside the module tree, publish under
  the writer lock and test backup, restore and interrupted file swaps.
  Preserve `survey_version_photos` during cleanup. Frozen assessments use
  their own report and evaluation. Keep customer field selection for print,
  clipboard, Excel and request lists in `survey/reports.py`. Shared branding
  lives in `src/netdeck/brand.py` with a fallback to existing MAC defaults.
- `src/netdeck/modules/desk/` and `frontend/src/routes/m/desk/`: notes,
  tasks and daily note (issue #25, built in stages). Markdown bodies are the
  only source of truth; `desk/store.py` rebuilds the search row and image
  references in the same write transaction on every change. Every mutation
  is revision-checked and announced as `desk.changed` with the tab's client
  id. Images are stored byte-identical as `images/<sha256>.<ext>` and removed
  24 h after their last reference by `desk/images.py`. The CodeMirror editor
  only decorates; never let it rewrite Markdown. Keep `policy.ts` the single
  rule for what renders as an image or opens as a link. `desk/tasks.py` is
  the only parser of checkbox lines (the frontend never parses tasks);
  `desk/board.py` holds line patches (checked against the exact line text),
  promotion, "+ Task" and the placement of task notes for the Tasks view.
  `desk/lines.py` removes, moves and restores a line with its nested lines; the
  answer carries what the undo needs.
  `group()` in `desk/board.py` is the only rule for the section of a task (due,
  focus, planned, stale, open, done); the UI and the agent tools read it from
  the rows. A line's date is the suffix `⏳ YYYY-MM-DD`; `desk_tasks.since` is the
  day its text last changed and survives every reindex of the same text.
  Keep date-bound saves and clears in `desk/daily.py` and the dashboard and
  Start counts in `desk/dashboard.py`. The daily editor shares `NoteEditor`
  with ordinary notes. Desk opens the dashboard, with notes at `/m/desk/notes`.
  `TaskView` is shared by `/m/desk/tasks` and the right dashboard column, whose
  overview is `TaskSections`. `TaskMenu` is the one menu for tasks. In the dashboard
  the view saves the open daily note before changing one of its lines and hands the
  stored line to its editor. Lists restore their state on the way back with
  SvelteKit's `snapshot` (per history entry); `back.ts` holds the `?from=` links.
  Keep ZIP validation and temporary previews in `desk/transfer.py`, Markdown
  conversion in `desk/markdown.py` and the copyable guide in `docs/desk-format.md`.
  Test native round trips, converted ZIPs, conflicts and rollback after image
  installation. Import commits publish one batched `desk.changed` event.
  The daily launcher uses `netdeck open /m/desk?focus=daily`.
- `src/netdeck/modules/sketch/` and `frontend/src/routes/m/sketch/`: sketches
  with Excalidraw (issue #54). Scene, images, previews and
  versions are all in the database, so a save is one transaction. Images keep
  their bytes, are named by SHA-256 and leave with their last reference
  (current state or version). Every save brings its own preview or clears the
  old one, so an outdated one never shows. `sketch/store.py` alone decides when a
  version is kept (new editing session, before a restore, before every change by
  an agent) and limits them to 10.
  `editor.ts` is the only file that knows Excalidraw and React; load it through
  `load.ts`. A page that only shows sketches must not load it, except to draw a
  missing preview. Compare drawings with `fingerprint()`, so looking at a sketch
  never saves it. A Desk note refers to a
  sketch with `![title](sketch:<uuid>)`; Desk stores no other data about it, and
  `store.SKETCH_REF` and `policy.ts` are the only rules for the syntax. Other
  pages open a sketch through `sketchpad` in `lib/sketches.svelte.ts`: the shell
  renders it on top of the page, which stays mounted below. A new sketch exists,
  and is reported to the page below, only from its first shape.
  `sketch/style.py` defines the drawing defaults in the `sketch.style` setting.
  The editor and agent tools read them from `/api/m/sketch/style`. Apply them only
  to new elements and keep them out of scene data and revision tracking.
  `sketch/drawing.py` is the only translation between Excalidraw elements and what
  agents see (devices, links, texts) and holds the automatic layout. It never
  moves an element without an explicit position. Its text widths are estimates;
  the browser measures. A change by an agent has no stored preview: `needPreview` in
  `lib/sketches.svelte.ts` lets the next browser that shows the sketch draw it.
  `sketch/render.py` converts those previews to PNG for MCP and renders simple topologies
  on demand when the browser preview is missing. An MCP image read never saves a preview.
  `excalidraw()` in `frontend/vite.config.ts` adapts the package at build time
  (no CDN, no WebAssembly, images unchanged, missing German texts from
  `frontend/vendor/excalidraw-german.ts`) and stops the build if an update moves
  one of these places. `frontend/vendor/no-mermaid` replaces Mermaid. After an
  update of Excalidraw also run `npm audit` and `e2e/sketch.spec.ts`.
- `src/netdeck/static/`: built UI, git-ignored, bundled into the wheel.
- `frontend/`: SvelteKit SPA (adapter-static) with Vitest unit tests
  (`src/**/*.spec.ts`) and Playwright end-to-end tests (`e2e/`).
  `frontend/scripts/fetch-calculator.mjs` copies the bandwidth calculator
  from a pinned commit (checked by SHA-256) into `frontend/static/apps/`.
  `frontend/scripts/copy-excalidraw-fonts.mjs` copies the fonts of the sketch
  editor into `frontend/static/excalidraw/` and the app font for the offline page into
  `frontend/static/fonts/`.
  The same-origin iframe passes the theme via `data-netdeck` and the language via
  `data-language`; the page starts the calculator again when the language changes. Keep the
  standalone link free of embed settings.
- Look: tool shape of the shared app standard (`data-shape="tool"`). Take colours from
  `frontend/src/tokens.css` (a copy of the sgstack template with the blue accent) and never
  write raw ones, except on paper: `Print.svelte` and `ReportView.svelte` keep their own
  sizes and colours, because customer reports do not follow the look of the app.
  The page must not move while something is saved: what changes in a header gets
  `.savestate`, and headers wrap only up to 1100 px. Ask before something final with
  `ask()` from `lib/ask.svelte.ts`, never with `window.confirm`. It does not stop the
  page: hold on to what the question was about and check after the answer that it is still
  the same (`e2e/dialogs.spec.ts`). Everything has to fit at
  720 and 960 px (half a screen); `e2e/look.spec.ts` checks both.
- Languages: `frontend/src/lib/i18n/` holds every text of the UI, `de.ts` (the type) and
  `en.ts`. Read them as `tr.<area>.<key>`, dates and numbers with `locale()`. Changing the
  language only draws again and must never mount anything again (`e2e/language.spec.ts`).
  So never keep a text in a constant at module level or compare with one: use a getter,
  a function or `$derived`, and codes for state. Values that are stored in German (MAC
  statuses, names of dashboard sections) stay German and are only translated for display.
  The API, `/mcp` and stored reports keep their German messages. Each one is listed in
  `src/netdeck/messages.json` with a code and an English text; the API adds `code` to
  `detail`, and `serverText()` shows it in the chosen language. `tests/test_messages.py`
  fails for a message without an entry. Databases created since 0.20.0 have the setting
  `ui.default_language`: without a choice they follow the browser, older ones are German.
- `scripts/smoke_test.py`: release smoke test of an installed netdeck.

## Commands

```sh
uv sync                                   # Python setup
uv run ruff check && uv run ruff format --check
uv run pytest                             # Python tests
cd frontend && npm ci                     # frontend setup
npm run check && npm run lint && npm test # svelte-check, ESLint, Vitest
npm run build                             # UI into src/netdeck/static
npx playwright install chromium && npm run test:e2e  # needs the built UI and uv
uv run netdeck serve --dev --port 47810 --dev-host <LAN IP> --data-dir <test dir>  # test instance
uv build --wheel                          # wheel with the bundled UI (build the UI first)
```

On the Linux dev host, port 47800 is in the ephemeral range; use `--dev
--port` for test instances.

## Release

Merging a new version to `main` publishes it. In a PR, bump `version` in
`pyproject.toml` (`uv version <X.Y.Z>` also updates `uv.lock`), move
`## [Unreleased]` in CHANGELOG.md to `## [X.Y.Z] - <date>` and update the
compare links at the end of the file. Do not push tags by hand.

After the merge, `.github/workflows/ci.yml` runs all tests, builds the wheel
(including the built UI) and smoke-tests that file on a clean Windows runner
(install, `/api/health`, ping to `127.0.0.1` through the Windows ICMP API).
If `v<version>` does not exist yet, the `release` job then creates the tag and
the GitHub release with the wheel, `SHA256SUMS` and the CHANGELOG.md section as
notes; a missing section stops it. If the tag exists, nothing is published. If
a run fails, re-run it. Never move or reuse a tag. `netdeck update` relies on
the tag format, the wheel name and `SHA256SUMS`. Pull requests also build and
smoke-test the wheel, but never publish.

## Conventions

- Spec and architecture: issue #1 and its first comment (the one-time
  architecture decision). Read both before working on the platform.
- Target runtimes are native Windows and Linux desktops (installed with `uv
  tool install`); development happens on Linux. Desktop integration on Linux
  uses XDG desktop entries. Keep the code OS-neutral and the Windows CI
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
  transactions, migrations only after a successful backup. Schema versions
  live in `schema_versions`. SQLite `user_version` persists the restore
  generation for rejecting writes from stale assessment tabs.
- Live updates use exactly one event stream per browser tab; modules never
  open their own.
- No external requests at runtime (fonts, icons, scripts are bundled); keep
  the Content Security Policy strict and free of violations. The only
  outgoing request is the release check of `netdeck update`, run by the user.
- Performance: annotate route return types (`-> dict`, `-> list`); without them
  FastAPI serializes large answers several times slower. Import openpyxl and
  Pillow inside the functions that use them. Hold large API answers in
  `$state.raw` when they are only replaced as a whole.
- UI text is German with Swiss spelling ("ss", never "ß") and English; code, comments and
  docs are English. UI work: use the frontend-design skill and follow the
  agreed UI concept and mockups in `docs/mockups/` (start with its README).
- Never commit customer data, real device outputs, real IPs or host names;
  test fixtures must be anonymised and use documentation ranges
  (`192.0.2.0/24`, `example.com`).

## Deviations from baseline

- app-standard, login *(fixed)*: none, because netdeck answers only on loopback of the
  machine it runs on. Never put it behind a proxy, `tailscale serve` or Funnel; network
  access would require the standard login first.
- app-standard, migrations *(fixed)*: one version per module in `schema_versions`, because
  modules migrate independently; `user_version` counts restores.
- app-standard, headers *(fixed)*: `frame-ancestors 'self'` and inline styles, because the
  bandwidth calculator runs in a same-origin frame and Svelte and Excalidraw set styles.
- app-standard, backup *(fixed)*: a zip with database and files in the data directory and
  an optional second folder instead of `BACKUP_DIR`, because there is no container.
- app-standard, operation and configuration: a native program instead of a container, a
  fixed port, no `.env`, local time in the log, because it runs on Windows and Linux
  desktops.
- app-standard, API: `/api/` without `v1` and without published OpenAPI, because only the
  bundled UI and `/mcp` use it.
- app-standard, phone: no phone layout and no tab bar, because no phone can reach netdeck.
  320 and 412 px are no targets; half a PC screen is.
- app-standard, icons: the shapes are in `Icon.svelte` instead of `@lucide/svelte`, because
  they are few and partly drawn for netdeck.
- app-standard, longer text: notes up to 80 characters per line, because device output is
  formatted for 80 columns.
- app-standard, language: the choice is stored in the browser instead of a cookie,
  because the server renders no pages. The question library, customer reports and the
  entries in the start menu stay German.
- React, only inside `frontend/src/routes/m/sketch/editor.ts`, because
  Excalidraw is a React component (issue #54). Everything else stays Svelte.
