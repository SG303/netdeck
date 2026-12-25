# Survey library draft

The [105 decisions on issue #22](https://github.com/SG303/netdeck/issues/22#issuecomment-7745490515)
guide this third draft. This folder contains the German question catalog and
an interactive review tool. Netdeck bundles the same `library.json` in the
wheel. The assessment module pins the entire catalog when creating a project.
The standalone preview and the module share the Python validator in
`src/netdeck/modules/survey/validate.py`. The preview simulates a single site and
representative object. The app evaluates the rules against the actual
project, its sites and linked inventory objects in
`src/netdeck/modules/survey/rules.py`. Use **Umfang** for manual overrides.
The app also checks for continuous operation without a maintenance window
using the two corresponding answers.

## Review offline

Open `preview.html` in a browser and select `library.json`. The file stays
local. Only following a source link needs a network connection.

To validate the draft and build a single HTML file, run the following from
the repository root.

```sh
uv run python docs/survey/prepare.py
```

Open `docs/survey/build/fragenkatalog.html` directly in a browser. This generated
copy includes all entries and is ignored by Git. Rebuild it after edits.

The preview opens on **Neukunde · Erstgespräch**. Use **Filter → Pflichtfragen**
to isolate the eight mandatory items or **Zurücksetzen** for the full library.
The phase filter is independent of depth. **WLAN-Messung** covers the brief
and references to Ekahau. Analysis and measurements stay in Ekahau.

Every template opens its ordered interview. Switch phase for the separate
inventory and review. Reuse existing records and evidence for known facts.
The WLAN expansion and LAN replacement start with compact checklists.
Use **Weitere Gesprächsfragen** or **Weitere Fragen der Vorlage** to include
all depths of the selected topics. Changing phases restores the preset.
Conditional items still need their trigger. The first meeting and the
measurement brief use fixed shortlists across phases. Selecting a
manufacturer isolates optional platform questions for the template and
clearing it restores the interview. Without a template all definitions are
available, including conditional ones. Counts precede follow-ups. Expand a
question for visibility, answer choices, guidance and related rules.

## Try the rules

Open **Regeltest** for examples or select **Regel testen** inside a rule.
Each example represents one site and one object. A rule in isolation assumes
its input questions are active. Change their answers and open **Folgefragen
testen** for dependent inputs. Confirm a whole topic separately. Changing a
trigger removes inactive downstream answers from this temporary simulation.
Reloading clears all inputs.

This preview tests the catalog's conditions and actions. It uses answer
states for tables and free text, and representative values for numbers.
Project persistence, confirmation on reactivation, cross-site aggregation,
material calculations, date comparisons, personal overrides, the editor and
exports remain part of the planned module. No customer records are needed.

After installing the frontend development dependencies and Playwright
Chromium, run the focused browser tests from the repository root.

```sh
cd frontend && npm run test:e2e -- survey.spec.ts
```

## Edit the draft

Edit [library.json](library.json) following the [format decisions](https://github.com/SG303/netdeck/issues/22#issuecomment-7732937282)
and [portfolio scope](https://github.com/SG303/netdeck/issues/22#issuecomment-7733306720).
Keep stable IDs across wording changes. Assign a new ID when changing the
meaning or answer type. Reuse IDs in profiles and templates. Keep customer
information out of all files.

Format 1.2 requires an ordered interview `agenda` per template. An optional
`checklist` restricts the remaining phases, with an empty list meaning no
additional inventory. Otherwise use non-conditional technical and review
questions at the preset topic depths. Conditional questions depend on rules.
Content releases have a separate version. Retired IDs are never reused.
Column IDs (including existing `field_*` keys) stay with their fields when
reordering. A change of meaning or answer type requires a new ID. Shortening a
table or list keeps the ID. On an update, personal templates and rules lose only
the references that no longer exist, and columns added to a customized table are
appended. Existing assessments keep their pinned catalog.

An activation adds a missing question once in its own phase, even across
topic boundaries. Repeated triggers contribute reasons, not additional
entries. Topic expansion and depth suggestions require confirmation.
The latter include a `target_depth`. A required follow-up is displayed once.
Profiles are reference bundles.

Use `apply_to` for direct questions that cross scopes or object types.

| Value | Destination |
| --- | --- |
| `project_once` | One shared project answer from sites or objects |
| `sites` | Sites in scope for the project |
| `objects` | Relevant objects in the source site or project |
| `parent_site` | Site containing the source object |
| `rack_switches` | Switches installed in the source rack |
| `parent_rack` | Rack containing the source switch |
| `uplink_fibers` | Fiber links used by the source switch's uplinks |

Omit it for the same scope and object type. Topics can mix scopes. Without
a topic-wide destination, resolve each question in its own scope after
acceptance. Keep a site trigger local and share project answers only once.
Never fan out to unrelated objects or sites.

The preparation script checks the draft for duplicate entries, invalid
references, invalid agendas, duplicate triggers, incompatible rule conditions,
missing activation triggers and activation cycles. It covers the operators
used here. Product compatibility and release-specific recommendations still
require technical review.
