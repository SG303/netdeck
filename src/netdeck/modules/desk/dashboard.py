"""Desk dashboard and the smaller start-page snapshot."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta

from . import board, tasks


def snapshot(conn: sqlite3.Connection, today: date, summary: bool = False) -> dict:
    day = today.isoformat()
    counts = conn.execute(
        """SELECT
        count(*) FILTER (WHERE status IN ('open', 'waiting')) AS pending,
        count(*) FILTER (WHERE starred AND status IN ('open', 'waiting')) AS focus,
        count(*) FILTER (WHERE status='waiting' AND follow_up <= ?) AS due
        FROM desk_entries""",
        (day,),
    ).fetchone()
    lines = conn.execute("""SELECT count(*) AS pending, count(*) FILTER (WHERE t.starred) AS focus
        FROM desk_tasks t JOIN desk_entries e ON e.id=t.entry
        WHERE t.ref IS NULL AND NOT t.done
        AND (e.status='active' OR e.kind IN ('daily','task'))""").fetchone()
    totals = {
        "pending": counts["pending"] + lines["pending"],
        "focus": counts["focus"] + lines["focus"],
        "due": counts["due"],
    }
    if summary:
        return totals

    view = board.overview(conn)
    entries = {e["id"]: e for e in view["entries"]}
    for e in entries.values():
        del e["headings"]
    focus = []
    for row in view["rows"]:
        if row["kind"] == "task":
            task = entries[row["task"]]
            if task["starred"] and task["status"] != "done":
                focus.append({"entry": task, "text": task["title"], "line": None})
        elif not row["done"] and row["starred"]:
            focus.append(
                {
                    **row,
                    "entry": entries[row["entry"]],
                    "toggle": tasks.toggled(row["raw"]),
                    "star": tasks.starred(row["raw"]),
                }
            )
    waiting = sorted(
        (e for e in entries.values() if e["status"] == "waiting"),
        key=lambda e: e["follow_up"] or "z",
    )
    projects = [{"entry": entries[key], **progress} for key, progress in view["progress"].items()]
    # A reference can hold a note open even if the task is displayed under another host.
    unfinished = {
        r[0]
        for r in conn.execute("""SELECT DISTINCT t.entry FROM desk_tasks t
        LEFT JOIN desk_entries target ON target.id=t.ref AND target.kind='task'
        WHERE (t.ref IS NULL AND NOT t.done) OR target.status IN ('open','waiting')""")
    }
    stale = []
    for e in entries.values():
        if e["kind"] == "daily":
            continue
        if e["kind"] == "note" and e["id"] not in unfinished:
            continue
        if e["status"] == "done" or (e["follow_up"] and e["follow_up"] > day):
            continue
        age = today - datetime.fromisoformat(e["modified"]).astimezone().date()
        if age >= timedelta(days=14):
            stale.append({**e, "days": age.days})
    stale.sort(key=lambda e: e["modified"])
    recent = [
        dict(r)
        for r in conn.execute("""SELECT id,title,customer,modified FROM desk_entries
        WHERE kind != 'daily' ORDER BY modified DESC LIMIT 10""")
    ]
    return {
        "counts": totals,
        "focus": focus,
        "waiting": waiting,
        "projects": projects,
        "stale": stale,
        "recent": recent,
    }
