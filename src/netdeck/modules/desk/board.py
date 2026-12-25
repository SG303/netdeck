"""Tasks across entries (issue #25, stage 2): line patches, task notes, promotion,
"+ Task" and the data of the Tasks view.

Every change is checked against what the client saw: line patches against the
exact line text, task notes against their revision (decisions 9 and 11a).
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from datetime import date

from fastapi import HTTPException

from . import tasks
from .store import CHANGED, COLUMNS, clean, create, get_row, local_day, now, public, reindex

LINE_CHANGED = "Notiz wurde geändert. Bitte neu laden."
NO_TASK = "In dieser Zeile steht keine Aufgabe."
STALE_DAYS = 14


def write_body(conn: sqlite3.Connection, row: sqlite3.Row | dict, body: str) -> dict:
    stamp = now()
    conn.execute(
        "UPDATE desk_entries SET body=?, revision=revision+1, modified=? WHERE id=?",
        (body, stamp, row["id"]),
    )
    reindex(conn, row["id"], {c: row[c] for c in COLUMNS} | {"body": body}, stamp)
    return public(get_row(conn, row["id"]))


def checked_lines(row: sqlite3.Row, line: int, expected: str) -> list[str]:
    lines = row["body"].split("\n")
    if not 0 <= line < len(lines) or lines[line] != expected:
        raise HTTPException(409, LINE_CHANGED)
    return lines


def task_at(row: sqlite3.Row, line: int) -> tasks.Line:
    found = next((t for t in tasks.parse(row["body"]) if t.line == line and t.ref is None), None)
    if found is None:
        raise HTTPException(422, NO_TASK)
    return found


def patch_line(
    conn: sqlite3.Connection,
    entry_id: str,
    line: int,
    expected: str,
    op: str,
    due: str | None = None,
    text: str = "",
    since: str | None = None,
) -> dict:
    """Check-off, star, date or text: exactly one line changes (decision 9).

    `line` puts a whole earlier line back, `since` then restores its age.
    """
    row = get_row(conn, entry_id)
    lines = checked_lines(row, line, expected)
    task_at(row, line)
    if op == "date":
        lines[line] = tasks.dated(expected, due)
    elif op == "text":
        if not (text := clean(text)):
            raise HTTPException(422, "Bitte einen Text eingeben.")
        lines[line] = tasks.reworded(expected, text)
    elif op == "line":
        if "\n" in text or not tasks.TASK.match(text):
            raise HTTPException(422, NO_TASK)
        lines[line] = text
    else:
        lines[line] = tasks.toggled(expected) if op == "toggle" else tasks.starred(expected)
    entry = write_body(conn, row, "\n".join(lines))
    if since:
        conn.execute(
            "UPDATE desk_tasks SET since=? WHERE entry=? AND line=?", (since, entry_id, line)
        )
    return entry


def patch_task(
    conn: sqlite3.Connection,
    task_id: str,
    revision: int,
    done: bool | None,
    starred: bool | None,
    waiting: tuple[bool, str | None] | None = None,
    title: str | None = None,
) -> dict:
    """Check-off, star, date or title of a task note, also at a reference (decision 11a).

    `waiting` sets the status waiting with a date, or open.
    """
    row = get_row(conn, task_id)
    if row["kind"] != "task":
        raise HTTPException(422, "Keine Task-Notiz.")
    if row["revision"] != revision:
        raise HTTPException(409, CHANGED)
    status, follow_up = row["status"], row["follow_up"]
    if done is not None and done != (status == "done"):
        status, follow_up = ("done", None) if done else ("open", None)
    if waiting is not None:
        status, follow_up = ("waiting", waiting[1]) if waiting[0] else ("open", None)
    star = row["starred"] if starred is None else int(starred)
    title = row["title"] if title is None else clean(title)
    if not title:
        raise HTTPException(422, "Bitte einen Text eingeben.")
    stamp = now()
    conn.execute(
        """UPDATE desk_entries SET status=?, follow_up=?, starred=?, title=?,
               revision=revision+1, modified=? WHERE id=?""",
        (status, follow_up, star, title, stamp, task_id),
    )
    if title != row["title"]:
        reindex(conn, task_id, {c: row[c] for c in COLUMNS} | {"title": title}, stamp)
    return public(get_row(conn, task_id))


def promote(conn: sqlite3.Connection, entry_id: str, line: int, expected: str) -> tuple[dict, dict]:
    """A checkbox line becomes a task note and a reference to it, in one transaction."""
    row = get_row(conn, entry_id)
    lines = checked_lines(row, line, expected)
    task = task_at(row, line)
    created = create(
        conn,
        "task",
        {
            "title": clean(task.text)[:300],
            "customer": row["customer"],
            "ticket": row["ticket"],
            "person": row["person"],
            "status": "done" if task.done else "waiting" if task.due else "open",
            "follow_up": task.due,
            "starred": task.starred,
        },
    )
    lines[line] = tasks.reference_line(expected, created["id"], created["title"])
    return created, write_body(conn, row, "\n".join(lines))


def add_task(
    conn: sqlite3.Connection, entry_id: str, heading: int, expected: str, text: str
) -> dict:
    """A new checkbox line at the end of a phase ("+ Task", decision 26a)."""
    row = get_row(conn, entry_id)
    lines = row["body"].split("\n")
    headings = dict(tasks.headings(lines))
    if heading >= 0 and (heading not in headings or lines[heading] != expected):
        raise HTTPException(409, LINE_CHANGED)
    text = clean(text)
    if not text:
        raise HTTPException(422, "Bitte einen Text eingeben.")
    at, prefix = tasks.insert_point(lines, heading)
    lines.insert(at, prefix + text)
    return write_body(conn, row, "\n".join(lines))


# The Tasks view ----------------------------------------------------------------

ENTRY_COLUMNS = (
    "id, kind, title, type, customer, ticket, person, status, project, in_project, "
    "starred, follow_up, date, revision, created, modified"
)


def group(done: bool, due: str | None, starred: bool, days: int, today: date) -> str:
    """The one rule for where a task shows up. A planned task stays hidden until its day."""
    if done:
        return "done"
    if due and due <= today.isoformat():
        return "due"
    if starred:
        return "focus"
    if due:
        return "planned"
    return "stale" if days >= STALE_DAYS else "open"


def overview(
    conn: sqlite3.Connection, today: date, closed: bool = False, *, texts: bool = True
) -> dict:
    """Entries, task rows in display order and project progress.

    A task note appears exactly once: at its first reference (earliest-created
    active or daily note, in line order), otherwise on its own (decision 11a).
    Without `texts` no body is read: rows have no raw line and entries no headings.
    """
    entries = {
        r["id"]: dict(r)
        for r in conn.execute(
            f"""SELECT {ENTRY_COLUMNS},
                CASE
                    WHEN ? AND (EXISTS (
                        SELECT 1 FROM desk_tasks t WHERE t.entry = desk_entries.id AND t.ref IS NULL
                    ) OR instr(body, '#') > 0)
                    THEN body ELSE ''
                END AS body
                FROM desk_entries
                WHERE kind IN ('task', 'daily') OR status='active' OR ?
                ORDER BY created, id""",
            (int(texts), int(closed)),
        )
    }
    by_entry: dict[str, list[sqlite3.Row]] = defaultdict(list)
    for r in conn.execute("SELECT * FROM desk_tasks ORDER BY entry, position"):
        if r["entry"] in entries:
            by_entry[r["entry"]].append(r)

    bodies: dict[str, list[str]] = {}
    for key, entry in entries.items():
        body = entry.pop("body")
        if body:
            bodies[key] = body.split("\n")
        if texts:
            # Phases for "+ Task": the heading's line and text are its check (decision 26a).
            entry["headings"] = (
                [
                    {"line": i, "raw": bodies[key][i], "name": name}
                    for i, name in tasks.headings(bodies[key])
                ]
                if "#" in body
                else []
            )
        entry["project"] = bool(entry["project"])
        entry["starred"] = bool(entry["starred"])

    def is_task(key: str | None) -> bool:
        return bool(key) and key in entries and entries[key]["kind"] == "task"

    hosts = [
        key
        for key, e in entries.items()
        if e["kind"] == "daily" or (e["kind"] == "note" and e["status"] == "active")
    ]
    placed: dict[str, tuple[str, int]] = {}
    for key in hosts:  # entries are ordered by creation
        for r in by_entry[key]:
            if is_task(r["ref"]) and r["ref"] not in placed:
                placed[r["ref"]] = (key, r["line"])

    notes = {
        key: task_state(
            e["status"] == "done", e["follow_up"], e["starred"], local_day(e["modified"]), today
        )
        for key, e in entries.items()
        if e["kind"] == "task"
    }
    rows: list[dict] = []
    progress: dict[str, dict] = {}
    for key, entry in entries.items():
        if entry["kind"] == "task":
            if key not in placed:
                rows.append(
                    {"kind": "task", "entry": key, "task": key, "phase": "", "line": -1}
                    | notes[key]
                )
            for r in by_entry[key]:
                if r["ref"] is None:
                    step = line_row(key, r, bodies.get(key), today)
                    # Steps without a date or star of their own follow their task note.
                    if notes[key]["group"] in ("done", "planned") and step["group"] in (
                        "open",
                        "stale",
                    ):
                        step["group"] = notes[key]["group"]
                    rows.append(step)
            continue
        counted: set[str] = set()
        phases: dict[str, list[int]] = {}
        for r in by_entry[key]:
            if r["ref"] is None:
                rows.append(line_row(key, r, bodies.get(key), today))
                done = bool(r["done"])
            elif is_task(r["ref"]) and r["ref"] not in counted:
                counted.add(r["ref"])
                if placed.get(r["ref"]) == (key, r["line"]):
                    rows.append(
                        {
                            "kind": "task",
                            "entry": key,
                            "task": r["ref"],
                            "phase": r["phase"],
                            "line": r["line"],
                        }
                        | notes[r["ref"]]
                    )
                done = entries[r["ref"]]["status"] == "done"
            else:
                continue
            tally = phases.setdefault(r["phase"], [0, 0])
            tally[0] += done
            tally[1] += 1
        if entry["kind"] == "note" and entry["project"] and entry["status"] == "active":
            progress[key] = {
                "phases": [{"name": n, "done": d, "total": t} for n, (d, t) in phases.items()],
                "done": sum(d for d, _ in phases.values()),
                "total": sum(t for _, t in phases.values()),
                "related": 0,
            }
    # Open tasks that belong to a project but stand outside its own note, so a finished
    # plan does not hide them.
    for row in rows:
        if row["done"] if row["kind"] == "line" else row["group"] == "done":
            continue
        item = row["task"] if row["kind"] == "task" else row["entry"]
        host = placed[item][0] if item in placed else item
        for project in {entries[item]["in_project"], entries[host]["in_project"]} - {host}:
            if project in progress:
                progress[project]["related"] += 1
    return {"entries": list(entries.values()), "rows": rows, "progress": progress}


def task_state(done: bool, due: str | None, starred: bool, since: date, today: date) -> dict:
    days = (today - since).days
    return {"date": due, "days": days, "group": group(done, due, starred, days, today)}


def line_row(entry: str, r: sqlite3.Row, lines: list[str] | None, today: date) -> dict:
    return {
        "kind": "line",
        "entry": entry,
        "line": r["line"],
        "raw": lines[r["line"]] if lines is not None else "",
        "text": r["text"],
        "done": bool(r["done"]),
        "starred": bool(r["starred"]),
        "phase": r["phase"],
        "since": r["since"],
        **task_state(
            bool(r["done"]), r["due"], bool(r["starred"]), date.fromisoformat(r["since"]), today
        ),
    }
