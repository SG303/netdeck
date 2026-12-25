"""Tasks across entries (issue #25, stage 2): line patches, task notes, promotion,
"+ Task" and the data of the Tasks view.

Every change is checked against what the client saw: line patches against the
exact line text, task notes against their revision (decisions 9 and 11a).
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict

from fastapi import HTTPException

from . import tasks
from .store import CHANGED, COLUMNS, clean, create, get_row, now, public, reindex

LINE_CHANGED = "Notiz wurde geändert. Bitte neu laden."
NO_TASK = "In dieser Zeile steht keine Aufgabe."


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


def patch_line(conn: sqlite3.Connection, entry_id: str, line: int, expected: str, op: str) -> dict:
    """Check-off or star: exactly one line changes (decision 9)."""
    row = get_row(conn, entry_id)
    lines = checked_lines(row, line, expected)
    task_at(row, line)
    lines[line] = tasks.toggled(expected) if op == "toggle" else tasks.starred(expected)
    return write_body(conn, row, "\n".join(lines))


def patch_task(
    conn: sqlite3.Connection,
    task_id: str,
    revision: int,
    done: bool | None,
    starred: bool | None,
) -> dict:
    """Check-off or star of a task note, also when shown at a reference (decision 11a)."""
    row = get_row(conn, task_id)
    if row["kind"] != "task":
        raise HTTPException(422, "Keine Task-Notiz.")
    if row["revision"] != revision:
        raise HTTPException(409, CHANGED)
    status, follow_up = row["status"], row["follow_up"]
    if done is not None and done != (status == "done"):
        status, follow_up = ("done", None) if done else ("open", None)
    star = row["starred"] if starred is None else int(starred)
    conn.execute(
        """UPDATE desk_entries SET status=?, follow_up=?, starred=?,
               revision=revision+1, modified=? WHERE id=?""",
        (status, follow_up, star, now(), task_id),
    )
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
            "status": "done" if task.done else "open",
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


def overview(
    conn: sqlite3.Connection,
    closed: bool = False,
    *,
    include_headings: bool = True,
    raw_lines: str = "all",
) -> dict:
    """Entries, task rows in display order and project progress.

    A task note appears exactly once: at its first reference (earliest-created
    active or daily note, in line order), otherwise on its own (decision 11a).
    """
    focus_only = raw_lines == "focus"
    task_filter = "t.ref IS NULL AND NOT t.done AND t.starred" if focus_only else "t.ref IS NULL"
    entries = {
        r["id"]: dict(r)
        for r in conn.execute(
            f"""SELECT {ENTRY_COLUMNS},
                CASE
                    WHEN EXISTS (
                        SELECT 1 FROM desk_tasks t WHERE t.entry = desk_entries.id AND {task_filter}
                    ) OR (? AND instr(body, '#') > 0)
                    THEN body ELSE ''
                END AS body
                FROM desk_entries
                WHERE kind IN ('task', 'daily') OR status='active' OR ?
                ORDER BY created, id""",
            (int(include_headings), int(closed)),
        )
    }
    by_entry: dict[str, list[sqlite3.Row]] = defaultdict(list)
    for r in conn.execute("SELECT * FROM desk_tasks ORDER BY entry, position"):
        if r["entry"] in entries:
            by_entry[r["entry"]].append(r)

    bodies: dict[str, list[str]] = {}
    for key, entry in entries.items():
        body = entry.pop("body")
        has_heading = include_headings and "#" in body
        needs_lines = has_heading or bool(body)
        if needs_lines:
            lines = body.split("\n")
            bodies[key] = lines
        if include_headings:
            # Phases for "+ Task": the heading's line and text are its check (decision 26a).
            entry["headings"] = (
                [{"line": i, "raw": lines[i], "name": name} for i, name in tasks.headings(lines)]
                if has_heading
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

    rows: list[dict] = []
    progress: dict[str, dict] = {}
    for key, entry in entries.items():
        if entry["kind"] == "task":
            if key not in placed:
                rows.append({"kind": "task", "entry": key, "task": key, "phase": "", "line": -1})
            rows.extend(
                line_row(key, r, bodies.get(key)) for r in by_entry[key] if r["ref"] is None
            )
            continue
        counted: set[str] = set()
        phases: dict[str, list[int]] = {}
        for r in by_entry[key]:
            if r["ref"] is None:
                rows.append(line_row(key, r, bodies.get(key)))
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
            }
    return {"entries": list(entries.values()), "rows": rows, "progress": progress}


def line_row(entry: str, r: sqlite3.Row, lines: list[str] | None) -> dict:
    return {
        "kind": "line",
        "entry": entry,
        "line": r["line"],
        "raw": lines[r["line"]] if lines is not None else "",
        "text": r["text"],
        "done": bool(r["done"]),
        "starred": bool(r["starred"]),
        "phase": r["phase"],
    }
