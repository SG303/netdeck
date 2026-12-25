"""Desk dashboard and the smaller start-page snapshot."""

from __future__ import annotations

import sqlite3
from datetime import date

from . import board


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
    lines = conn.execute(
        """SELECT count(*) AS pending, count(*) FILTER (WHERE t.starred) AS focus,
        count(*) FILTER (WHERE t.due <= ?) AS due
        FROM desk_tasks t JOIN desk_entries e ON e.id=t.entry
        WHERE t.ref IS NULL AND NOT t.done
        AND (e.status='active' OR e.kind IN ('daily','task'))""",
        (day,),
    ).fetchone()
    totals = {
        "pending": counts["pending"] + lines["pending"],
        "focus": counts["focus"] + lines["focus"],
        "due": counts["due"] + lines["due"],
    }
    if summary:
        return totals

    view = board.overview(conn, today, texts=False)
    entries = {e["id"]: e for e in view["entries"]}
    projects = [{"entry": entries[key], **progress} for key, progress in view["progress"].items()]
    recent = [
        dict(r)
        for r in conn.execute("""SELECT id,title,customer,modified FROM desk_entries
        WHERE kind != 'daily' ORDER BY modified DESC LIMIT 10""")
    ]
    return {"counts": totals, "projects": projects, "recent": recent}
