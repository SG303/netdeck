"""Date-bound notes. Both id and revision matter if a day was cleared and recreated."""

from __future__ import annotations

import sqlite3
import uuid
from datetime import date

from fastapi import HTTPException

from . import board, store


def load(conn: sqlite3.Connection, day: date) -> dict | None:
    row = conn.execute("SELECT * FROM desk_entries WHERE date=?", (day.isoformat(),)).fetchone()
    return store.public(row) if row else None


def save(
    conn: sqlite3.Connection, day: date, entry_id: str | None, revision: int, body: str
) -> dict | None:
    current = load(conn, day)
    if (entry_id, revision) != ((current["id"], current["revision"]) if current else (None, 0)):
        raise HTTPException(409, store.CHANGED)
    body = store.normalize_body(body)
    if not body.strip():
        if current:
            store.delete(conn, current["id"], revision)
        return None
    if current:
        if body == current["body"]:
            return current
        return board.write_body(conn, current, body)
    stamp = store.now()
    key = str(uuid.uuid4())
    conn.execute(
        """INSERT INTO desk_entries (id,kind,title,status,date,body,created,modified)
                    VALUES (?, 'daily', ?, 'active', ?, ?, ?, ?)""",
        (key, f"Tagesnotiz {day:%d.%m.%Y}", day.isoformat(), body, stamp, stamp),
    )
    entry = store.public(store.get_row(conn, key))
    store.reindex(conn, key, entry, stamp)
    return entry
