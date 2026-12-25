"""Remove, move and restore checkbox lines together with the lines nested under them.

A removal returns what restores it, so the UI can offer the way back. Blank daily
notes are deleted, as in the editor.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import date

from fastapi import HTTPException

from . import board, daily, store, tasks

NO_PLACE = "An dieser Stelle lässt sich kein Task einfügen."


def write(conn: sqlite3.Connection, row: sqlite3.Row, lines: list[str]) -> dict | None:
    body = store.normalize_body("\n".join(lines))
    if row["kind"] == "daily" and not body.strip():
        store.delete(conn, row["id"], row["revision"])
        return None
    return board.write_body(conn, row, body)


def block_end(lines: list[str], at: int) -> int:
    """Index after the task and everything indented deeper than it."""
    level = tasks.indent(lines[at])
    end = at + 1
    for index in range(at + 1, len(lines)):
        if not lines[index].strip():
            continue
        if tasks.indent(lines[index]) <= level:
            break
        end = index + 1
    return end


def cut(row: sqlite3.Row, conn: sqlite3.Connection, line: int, expected: str):
    """The remaining lines, the block, and what puts it back."""
    lines = board.checked_lines(row, line, expected)
    board.task_at(row, line)
    end = block_end(lines, line)
    block = lines[line:end]
    since = {
        r["line"] - line: r["since"]
        for r in conn.execute(
            "SELECT line, since FROM desk_tasks WHERE entry=? AND line>=? AND line<?",
            (row["id"], line, end),
        )
    }
    undo = {
        "line": line,
        "before": lines[line - 1] if line else None,
        "block": "\n".join(block),
        "since": since,
    }
    return lines[:line] + lines[end:], block, undo


def text_end(lines: list[str]) -> int:
    """Index after the last line with text."""
    return next((i + 1 for i in range(len(lines) - 1, -1, -1) if lines[i].strip()), 0)


def insert(lines: list[str], at: int, block: list[str]) -> list[str]:
    out = lines[:at] + block + lines[at:] if lines != [""] else block
    # Inside an open code block the line would silently stop being a task.
    if not any(t.line == at and t.ref is None for t in tasks.parse("\n".join(out))):
        raise HTTPException(422, NO_PLACE)
    return out


def shifted(block: list[str], indent: str = "") -> list[str]:
    """The block with its task at another indentation; numbers become a dash."""
    own = block[0][: len(block[0]) - len(block[0].lstrip(" \t"))]
    out = [
        line[len(own) :] if line.startswith(own) else "  " + line.lstrip(" \t") for line in block
    ]
    out[0] = re.sub(r"^\d{1,9}[.)]", "-", out[0])
    return [indent + line if line.strip() else line for line in out]


def remove(
    conn: sqlite3.Connection, entry_id: str, line: int, expected: str
) -> tuple[dict | None, dict]:
    row = store.get_row(conn, entry_id)
    rest, _, undo = cut(row, conn, line, expected)
    return write(conn, row, rest), undo


def move(
    conn: sqlite3.Connection,
    entry_id: str,
    line: int,
    expected: str,
    target_id: str | None,
    day: date | None,
) -> dict:
    """To the end of a daily note, or before the first heading of an active note."""
    row = store.get_row(conn, entry_id)
    if day:
        found = daily.load(conn, day)
        target_id = found["id"] if found else None
    elif not target_id:
        raise HTTPException(422, "Bitte ein Ziel wählen.")
    if target_id == entry_id:
        raise HTTPException(422, "Der Task ist bereits in dieser Notiz.")
    rest, block, undo = cut(row, conn, line, expected)
    if target_id:
        target = store.get_row(conn, target_id)
        if target["kind"] == "task" or target["status"] != "active":
            raise HTTPException(422, "Ziel ist keine aktive Notiz.")
        lines = target["body"].split("\n")
        if target["kind"] == "daily":
            at, block = text_end(lines), shifted(block)
        else:
            at, prefix = tasks.insert_point(lines, -1)
            block = shifted(block, prefix[: len(prefix) - len(prefix.lstrip(" \t"))])
        stored = write(conn, target, insert(lines, at, block))
    else:
        assert day is not None
        at, block = 0, shifted(block)
        stored = daily.save(conn, day, None, 0, "\n".join(block))
    assert stored is not None
    return {
        "entry": write(conn, row, rest),
        "target": stored,
        "undo": undo,
        "moved": {"entry": stored["id"], "line": at, "block": "\n".join(block)},
    }


def restore(
    conn: sqlite3.Connection, entry_id: str, day: date | None, undo: dict, moved: dict | None
) -> tuple[dict, dict | None]:
    """Takes a removal or a move back. If the note changed at the old place, the task
    goes to its end instead of getting lost."""
    other = None
    if moved:
        target = store.get_row(conn, moved["entry"])
        lines, block = target["body"].split("\n"), moved["block"].split("\n")
        at = moved["line"]
        if lines[at : at + len(block)] != block:
            raise HTTPException(409, board.LINE_CHANGED)
        other = write(conn, target, lines[:at] + lines[at + len(block) :])

    row = conn.execute("SELECT * FROM desk_entries WHERE id=?", (entry_id,)).fetchone()
    if row is None and day:  # the removal emptied the daily note, or it was written again
        found = daily.load(conn, day)
        row = store.get_row(conn, found["id"]) if found else None
    elif row is None:
        raise HTTPException(404, "Notiz nicht gefunden.")
    lines = row["body"].split("\n") if row else [""]
    at, block, before = undo["line"], undo["block"].split("\n"), undo["before"]
    if at > len(lines) or (at and lines[at - 1] != before):
        at, block = text_end(lines), shifted(block)
    lines = insert(lines, at, block)
    if row:
        entry = write(conn, row, lines)
    else:
        assert day is not None
        entry = daily.save(conn, day, None, 0, "\n".join(lines))
    assert entry is not None
    for offset, since in undo["since"].items():
        conn.execute(
            "UPDATE desk_tasks SET since=? WHERE entry=? AND line=?",
            (str(since), entry["id"], at + offset),
        )
    return entry, other
