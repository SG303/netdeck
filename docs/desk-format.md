# Desk Markdown ZIP v1

To convert notes for netdeck, create one ZIP with UTF-8 Markdown and local
images. Preserve the original wording, checkboxes, code, links and dates.
Never invent missing facts. Do not include credentials or fetch remote files.
If anything cannot be converted, list it separately for the user.

## Layout

- Put notes and task notes in `notes/<slug>-<first 8 UUID characters>.md`.
  Lowercase the title, map ä/ö/ü to ae/oe/ue, replace runs of non-ASCII
  letters or digits with a hyphen, trim hyphens and use at most 60 characters.
  Use `notiz` if empty. Desk uses the full UUID if short names collide.
- Use `daily/YYYY-MM-DD.md` for daily notes. Set kind and date explicitly.
- Put PNG, JPEG, WebP and GIF files in `images/`.
- **For conversion**, omit `desk-format.txt`. Desk hashes images, converts
  `![[image.png]]` and local Markdown images, and resolves `[[Title]]`,
  `[[Title|Label]]` and `[[Title#Section]]` to notes by unique title, including
  existing Desk notes. Sections link to the note. Unresolved targets remain
  text and appear in the preview. Code spans and blocks stay literal.
- **Native exports** include `desk-format.txt` containing `desk-format 1`.
  Images use their lowercase SHA-256 plus .png, .jpg, .webp or .gif.
  Use `![label](../images/<hash>.png)` in Markdown. Desk stores these as
  `images/<hash>.png`. Native archives keep literal wiki syntax unchanged.
  Internal links use `[label](desk:<uuid>)`.
- `![title](sketch:<uuid>)` shows a netdeck sketch. The archive contains only this
  reference, not the sketch. Never create such references during a conversion.

## Markdown

Start each file with a flat metadata block. Use one key per line. Write
strings as JSON strings, flags as true or false, dates as YYYY-MM-DD and
timestamps in UTC with a Z or +00:00 suffix. Plain unquoted strings also work.
Omit absent fields. The body starts immediately after the closing delimiter.

```markdown
---
id: "178b2744-1989-40f0-b590-7b7b53a47ca1"
kind: "note"
title: "Network upgrade"
project: true
status: "active"
created: 2026-01-01T12:00:00.000Z
---
## Preparation
- [x] Record inventory
- [ ] Confirm maintenance window ⭐
```

- Common fields are id (unique lowercase UUID), kind (note, task or daily),
  title, created and modified. Defaults are a new UUID, note, file stem,
  import time and created. Supply stable IDs and timestamps for repeat imports.
  Reimporting files without IDs can create duplicates.
- Notes and tasks accept customer, ticket, person and in_project (UUID of
  a project note). Projects cannot be nested. Missing projects are reported
  and the association is dropped.
- Notes accept type, project (default false) and status (active or closed).
- Tasks accept status (open, waiting or done), starred (default false) and
  follow_up (local calendar date, only for waiting tasks).
- Daily notes require date (unique local day) and a nonblank body. Desk
  derives the title. Omit task, project and customer fields.
- Checkbox lines in the Markdown body are tasks. A trailing space and ⭐
  sets focus. A trailing space and `⏳ YYYY-MM-DD` (before the ⭐) sets the day
  from which the task is due; Desk hides the task until then. A list item containing just a Desk link to a task note is a
  task reference. Preserve line breaks. Desk normalises CRLF/CR to LF.

## Import

Use an unencrypted stored or deflated ZIP up to 50 MiB, 5000 entries and
250 MiB unpacked. Each Markdown file including metadata is limited to
1,000,000 bytes and each image to 10 MiB. Use relative paths without
parent segments or symlinks. Preview first. Existing IDs and daily dates
are never overwritten. Identical entries are skipped and conflicts listed.
Only new entries and their referenced images are installed on confirmation.
An invalid entry blocks the import. Cancel or wait one hour to discard a
preview. Use netdeck backups for full recovery, including settings.
