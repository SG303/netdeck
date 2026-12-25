"""Desk entries: Markdown is the source of truth, everything else is derived.

Every change of a body rebuilds the search row and the image references of
that entry inside the same write transaction (issue #25, decision 8).
"""

from __future__ import annotations

import re
import sqlite3
import uuid
from datetime import UTC, date, datetime, timedelta

from fastapi import HTTPException

from . import tasks

SCHEMA = """
CREATE TABLE desk_entries (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('note', 'task', 'daily')),
    title TEXT NOT NULL DEFAULT '',
    type TEXT NOT NULL DEFAULT '',
    customer TEXT NOT NULL DEFAULT '',
    ticket TEXT NOT NULL DEFAULT '',
    person TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    project INTEGER NOT NULL DEFAULT 0,
    in_project TEXT REFERENCES desk_entries(id) ON DELETE SET NULL,
    starred INTEGER NOT NULL DEFAULT 0,
    follow_up TEXT,
    date TEXT UNIQUE,
    body TEXT NOT NULL DEFAULT '',
    revision INTEGER NOT NULL DEFAULT 1,
    created TEXT NOT NULL,
    modified TEXT NOT NULL
);
CREATE INDEX desk_entries_modified ON desk_entries(modified);
CREATE INDEX desk_entries_member ON desk_entries(in_project);
CREATE TABLE desk_images (
    name TEXT PRIMARY KEY,
    size INTEGER NOT NULL,
    unreferenced_since TEXT
);
CREATE TABLE desk_image_refs (
    entry TEXT NOT NULL REFERENCES desk_entries(id) ON DELETE CASCADE,
    image TEXT NOT NULL,
    PRIMARY KEY (entry, image)
);
CREATE INDEX desk_image_refs_image ON desk_image_refs(image);
CREATE VIRTUAL TABLE desk_search USING fts5(
    id UNINDEXED, title, fields, body, tokenize = 'trigram'
);
"""

# Stage 2: the derived task index (decision 8).
TASKS_SCHEMA = """
CREATE TABLE desk_tasks (
    entry TEXT NOT NULL REFERENCES desk_entries(id) ON DELETE CASCADE,
    line INTEGER NOT NULL,
    text TEXT NOT NULL,
    done INTEGER NOT NULL,
    starred INTEGER NOT NULL,
    phase TEXT NOT NULL,
    position INTEGER NOT NULL,
    ref TEXT,
    PRIMARY KEY (entry, line)
);
CREATE INDEX desk_tasks_ref ON desk_tasks(ref);
"""

# The date of a checkbox line, and the local day since which its text is unchanged.
DATES_SCHEMA = """
ALTER TABLE desk_tasks ADD COLUMN due TEXT;
ALTER TABLE desk_tasks ADD COLUMN since TEXT NOT NULL DEFAULT '';
"""

BODY_LIMIT = 1_000_000
STATUSES = {"note": ("active", "closed"), "task": ("open", "waiting", "done")}
IMAGE_NAME = r"[0-9a-f]{64}\.(?:png|jpg|webp|gif)"
IMAGE_REF = re.compile(rf"!\[[^\]\n]*\]\((?:\.\./)?images/({IMAGE_NAME})\)")
# A sketch in a note is an image with its own scheme: ![Title](sketch:<uuid>). Desk only
# stores the reference; the sketch module knows the picture.
SKETCH_REF = re.compile(rf"!?\[((?:\\.|[^\]\\\n])*)\]\(sketch:({tasks.UUID})\)")
LINK_TARGET = re.compile(r"\]\([^)\s]*\)")
IMAGE_MARKUP = re.compile(r"!\[[^\]\n]*\]\([^)\s]*\)")
CHANGED = "Diese Notiz wurde anderswo geändert."
EXCERPT = 220
EXCERPT_PREFIX = 4096


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def local_day(stamp: str) -> date:
    return datetime.fromisoformat(stamp).astimezone().date()


def normalize_body(body: str) -> str:
    body = body.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    if len(body.encode("utf-8")) > BODY_LIMIT:
        raise HTTPException(413, "Notiz grösser als 1 MB.")
    return body


def clean(text: str) -> str:
    return " ".join(text.split())


def index_text(body: str) -> str:
    """Searchable body: image references and link targets removed, titles of sketches kept."""
    return LINK_TARGET.sub("]", IMAGE_MARKUP.sub(" ", SKETCH_REF.sub(r"[\1]", body)))


def public(row: sqlite3.Row) -> dict:
    entry = dict(row)
    entry["project"] = bool(entry["project"])
    entry["starred"] = bool(entry["starred"])
    return entry


def get_row(conn: sqlite3.Connection, entry_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM desk_entries WHERE id=?", (entry_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Notiz nicht gefunden.")
    return row


def prepare(kind: str, fields: dict) -> dict:
    """Validated column values for a note or a task note."""
    values = {
        key: clean(fields.get(key) or "") for key in ("title", "customer", "ticket", "person")
    }
    values["title"] = values["title"] or "Ohne Titel"
    values["type"] = clean(fields.get("type") or "") if kind == "note" else ""
    status = fields.get("status") or STATUSES[kind][0]
    if status not in STATUSES[kind]:
        raise HTTPException(422, "Ungültiger Status.")
    values["status"] = status
    values["project"] = int(bool(fields.get("project")) and kind == "note")
    values["in_project"] = fields.get("in_project") or None
    values["starred"] = int(bool(fields.get("starred")) and kind == "task")
    # Only waiting task notes have a follow-up date (decision 12).
    follow_up = fields.get("follow_up") if status == "waiting" else None
    values["follow_up"] = str(follow_up) if follow_up else None
    values["body"] = normalize_body(fields.get("body") or "")
    return values


def check_project(
    conn: sqlite3.Connection, entry_id: str, values: dict, before: str | None
) -> None:
    """Decision 3a: one level, only active project notes are offered as new choices."""
    target = values["in_project"]
    if target is None:
        return
    if target == entry_id or values["project"]:
        raise HTTPException(422, "Ein Projekt kann nicht in einem anderen Projekt liegen.")
    row = conn.execute(
        "SELECT kind, project, status FROM desk_entries WHERE id=?", (target,)
    ).fetchone()
    if row is None or row["kind"] != "note" or not row["project"]:
        raise HTTPException(422, "Projekt nicht gefunden.")
    if target != before and row["status"] != "active":
        raise HTTPException(422, "Das Projekt ist abgeschlossen.")


def reindex(
    conn: sqlite3.Connection, entry_id: str, values: dict, stamp: str, since: str = ""
) -> None:
    """`since` is the first day of new tasks, by default the day of the change."""
    conn.execute("DELETE FROM desk_search WHERE id=?", (entry_id,))
    fields = " ".join(
        values[key] for key in ("type", "customer", "ticket", "person") if values[key]
    )
    conn.execute(
        "INSERT INTO desk_search (id, title, fields, body) VALUES (?,?,?,?)",
        (entry_id, values["title"], fields, index_text(values["body"])),
    )
    sync_images(conn, entry_id, values["body"], stamp)
    sync_tasks(conn, entry_id, values["body"], since or local_day(stamp).isoformat())


def sync_tasks(conn: sqlite3.Connection, entry_id: str, body: str, since: str) -> None:
    # A task keeps its first day while its text stays the same, wherever the line moves.
    known: dict[str, list[str]] = {}
    for row in conn.execute(
        "SELECT text, since FROM desk_tasks WHERE entry=? AND ref IS NULL ORDER BY line DESC",
        (entry_id,),
    ):
        known.setdefault(row["text"], []).append(row["since"])
    conn.execute("DELETE FROM desk_tasks WHERE entry=?", (entry_id,))
    conn.executemany(
        """INSERT INTO desk_tasks
               (entry, line, text, done, starred, phase, position, ref, due, since)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        [
            (
                entry_id,
                t.line,
                t.text,
                int(t.done),
                int(t.starred),
                t.phase,
                t.position,
                t.ref,
                t.due,
                known[t.text].pop() if t.ref is None and known.get(t.text) else since,
            )
            for t in tasks.parse(body)
        ],
    )


def index_all(conn: sqlite3.Connection) -> None:
    """Migration hook: build the task index for existing entries."""
    conn.execute("DELETE FROM desk_tasks")
    for row in conn.execute("SELECT id, body, date, modified FROM desk_entries").fetchall():
        sync_tasks(conn, row["id"], row["body"], first_day(row))


def first_day(entry: sqlite3.Row | dict) -> str:
    """Best guess for tasks of unknown age: the daily note's day or the last change."""
    return entry["date"] or local_day(entry["modified"]).isoformat()


def sync_images(conn: sqlite3.Connection, entry_id: str, body: str, stamp: str) -> None:
    new = set(IMAGE_REF.findall(body))
    old = {
        r[0] for r in conn.execute("SELECT image FROM desk_image_refs WHERE entry=?", (entry_id,))
    }
    for name in old - new:
        conn.execute("DELETE FROM desk_image_refs WHERE entry=? AND image=?", (entry_id, name))
    for name in new - old:
        conn.execute("INSERT INTO desk_image_refs (entry, image) VALUES (?,?)", (entry_id, name))
    for name in old ^ new:
        refresh_image(conn, name, stamp)


def refresh_image(conn: sqlite3.Connection, name: str, stamp: str) -> None:
    """Start the 24 h clock when the last reference goes, stop it when one comes back."""
    conn.execute(
        """UPDATE desk_images SET unreferenced_since = CASE
               WHEN EXISTS (SELECT 1 FROM desk_image_refs WHERE image = :name) THEN NULL
               ELSE coalesce(unreferenced_since, :stamp) END
           WHERE name = :name""",
        {"name": name, "stamp": stamp},
    )


COLUMNS = (
    "title",
    "type",
    "customer",
    "ticket",
    "person",
    "status",
    "project",
    "in_project",
    "starred",
    "follow_up",
    "body",
)


def create(conn: sqlite3.Connection, kind: str, fields: dict) -> dict:
    entry_id = str(uuid.uuid4())
    values = prepare(kind, fields)
    check_project(conn, entry_id, values, None)
    stamp = now()
    conn.execute(
        f"""INSERT INTO desk_entries (id, kind, {", ".join(COLUMNS)}, created, modified)
            VALUES (?, ?, {", ".join("?" * len(COLUMNS))}, ?, ?)""",
        (entry_id, kind, *(values[c] for c in COLUMNS), stamp, stamp),
    )
    reindex(conn, entry_id, values, stamp)
    return public(get_row(conn, entry_id))


def save(conn: sqlite3.Connection, entry_id: str, revision: int, fields: dict) -> tuple[dict, bool]:
    row = get_row(conn, entry_id)
    if row["revision"] != revision:
        raise HTTPException(409, CHANGED)
    if row["kind"] == "daily":
        raise HTTPException(422, "Tagesnotizen haben keine Felder.")
    values = prepare(row["kind"], fields)
    check_project(conn, entry_id, values, row["in_project"])
    if all(values[c] == row[c] for c in COLUMNS):
        return public(row), False
    stamp = now()
    conn.execute(
        f"""UPDATE desk_entries SET {", ".join(f"{c}=?" for c in COLUMNS)},
                revision=revision+1, modified=? WHERE id=?""",
        (*(values[c] for c in COLUMNS), stamp, entry_id),
    )
    reindex(conn, entry_id, values, stamp)
    return public(get_row(conn, entry_id)), True


def delete(conn: sqlite3.Connection, entry_id: str, revision: int) -> list[tuple[str, int]]:
    """Hard delete; members of a deleted project lose their membership (decision 3a)."""
    row = get_row(conn, entry_id)
    if row["revision"] != revision:
        raise HTTPException(409, CHANGED)
    members = conn.execute(
        """UPDATE desk_entries SET in_project=NULL, revision=revision+1
           WHERE in_project=? RETURNING id, revision""",
        (entry_id,),
    ).fetchall()
    stamp = now()
    sync_images(conn, entry_id, "", stamp)
    conn.execute("DELETE FROM desk_search WHERE id=?", (entry_id,))
    conn.execute("DELETE FROM desk_entries WHERE id=?", (entry_id,))
    return [(m["id"], m["revision"]) for m in members]


def detail(conn: sqlite3.Connection, entry_id: str) -> dict:
    entry = public(get_row(conn, entry_id))
    entry["members"] = [
        dict(r)
        for r in conn.execute(
            """SELECT id, kind, title, modified FROM desk_entries
               WHERE in_project=? ORDER BY modified DESC""",
            (entry_id,),
        )
    ]
    entry["parent"] = None
    if entry["in_project"]:
        parent = conn.execute(
            "SELECT id, title, project, status FROM desk_entries WHERE id=?",
            (entry["in_project"],),
        ).fetchone()
        if parent:
            entry["parent"] = {
                "id": parent["id"],
                "title": parent["title"],
                "shown": bool(parent["project"]) and parent["status"] == "active",
            }
    return entry


# Lists and search --------------------------------------------------------------


def terms_of(query: str) -> tuple[list[str], list[str]]:
    """Terms of 3+ characters go to the trigram index, shorter ones to the fields."""
    terms = query.split()
    return [t for t in terms if len(t) >= 3], [t for t in terms if len(t) < 3]


def phrase(term: str) -> str:
    return '"' + term.replace('"', '""') + '"'


def like(term: str) -> str:
    return "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def plain(body: str) -> str:
    """Readable one-line text of a body for excerpts."""
    text = index_text(body)
    text = re.sub(r"(?m)^\s*(?:#{1,6}\s+|>\s?|(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?)", "", text)
    text = re.sub(r"[*_`~]+|\[|\]", "", text)
    return clean(text)


def excerpt(body: str, terms: list[str]) -> list[dict]:
    """About 30 words around the first hit, as segments (no HTML)."""
    size = 4 * EXCERPT
    while True:
        # A prefix is enough for most notes; whole lines keep the markup intact.
        cut = body.find("\n", size)
        text = plain(body if cut < 0 else body[:cut])
        folded = text.casefold()
        hits = [i for i in (folded.find(t.casefold()) for t in terms) if i >= 0]
        if cut < 0 or (hits or not terms) and len(text) > min(hits, default=0) + 2 * EXCERPT:
            break
        size *= 4
    start = 0
    if hits:
        start = max(0, min(hits) - EXCERPT // 3)
        space = text.find(" ", start)
        start = space + 1 if start > 0 and 0 <= space < min(hits) else start
    piece = text[start : start + EXCERPT]
    if start + EXCERPT < len(text):
        piece = piece.rsplit(" ", 1)[0] + " …"
    if start:
        piece = "… " + piece
    return mark(piece, terms)


def mark(text: str, terms: list[str]) -> list[dict]:
    if not terms:
        return [{"text": text, "hit": False}] if text else []
    pattern = re.compile("|".join(re.escape(t) for t in sorted(terms, key=len, reverse=True)), re.I)
    out, pos = [], 0
    for match in pattern.finditer(text):
        if match.start() > pos:
            out.append({"text": text[pos : match.start()], "hit": False})
        out.append({"text": match.group(), "hit": True})
        pos = match.end()
    if pos < len(text):
        out.append({"text": text[pos:], "hit": False})
    return out


LIST_META_COLUMNS = (
    "e.id, e.kind, e.title, e.type, e.customer, e.ticket, e.status, e.project, "
    "e.in_project, e.date, e.modified"
)
LIST_COLUMNS = LIST_META_COLUMNS + ", e.body"


def _excerpt_from_prefix(
    conn: sqlite3.Connection, entry_id: str, prefix: str, body_bytes: int
) -> list[dict]:
    """Use the prefix read from SQLite unless markup or a long line requires the full body."""
    if body_bytes > EXCERPT_PREFIX:
        cut = prefix.find("\n", 4 * EXCERPT)
        if cut < 0:
            row = conn.execute("SELECT body FROM desk_entries WHERE id=?", (entry_id,)).fetchone()
            return excerpt(row[0] if row else prefix, [])
        text = plain(prefix[:cut])
        if len(text) <= 2 * EXCERPT:
            row = conn.execute("SELECT body FROM desk_entries WHERE id=?", (entry_id,)).fetchone()
            return excerpt(row[0] if row else prefix, [])
        piece = text[:EXCERPT]
        if len(text) > EXCERPT:
            piece = piece.rsplit(" ", 1)[0] + " …"
        return [{"text": piece, "hit": False}] if piece else []
    return excerpt(prefix, [])


def listing(conn: sqlite3.Connection, filters: dict) -> dict:
    where, params = [], []
    kind = filters.get("kind")
    if kind:
        where.append("e.kind = ?")
        params.append(kind)
    elif not filters.get("q", "").strip():
        where.append("e.kind IN ('note', 'task')")
    for key in ("type", "status"):
        if filters.get(key):
            where.append(f"e.{key} = ?")
            params.append(filters[key])
    if filters.get("customer"):
        where.append("lower(e.customer) = lower(?)")
        params.append(filters["customer"])
    if filters.get("project"):
        where.append("(e.id = ? OR e.in_project = ?)")
        params += [filters["project"]] * 2
    query = filters.get("q") or ""
    long, short = terms_of(query)
    if short and not long:
        return {"items": [], "hint": "Mindestens 3 Zeichen"}
    join = ""
    if long:
        join = "JOIN desk_search s ON s.id = e.id"
        where.append("desk_search MATCH ?")
        params.append(" ".join(phrase(t) for t in long))
    for term in short:
        where.append("(" + " OR ".join(f"e.{c} LIKE ? ESCAPE '\\'" for c in COLUMNS[:4]) + ")")
        params += [like(term)] * 4
    select = (
        LIST_COLUMNS
        if long
        else f"{LIST_META_COLUMNS}, substr(e.body, 1, {EXCERPT_PREFIX}) AS body, "
        "octet_length(e.body) AS body_bytes"
    )
    rows = conn.execute(
        f"""SELECT {select} FROM desk_entries e {join}
            WHERE {" AND ".join(where)} ORDER BY e.modified DESC LIMIT 500""",
        params,
    ).fetchall()
    terms = long + short
    items = []
    for row in rows:
        item = dict(row)
        item["project"] = bool(item["project"])
        body = item.pop("body")
        if long:
            item["excerpt"] = excerpt(body, long)
        else:
            item["excerpt"] = _excerpt_from_prefix(conn, item["id"], body, item.pop("body_bytes"))
        item["title_marks"] = mark(item["title"], terms) if query else []
        items.append(item)
    return {"items": items, "hint": ""}


def customers(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        # The bare column comes from the newest row of each group: its spelling wins.
        """SELECT customer, max(modified) FROM desk_entries WHERE customer <> ''
           GROUP BY lower(customer)"""
    ).fetchall()
    return sorted((r[0] for r in rows), key=str.casefold)


def projects(conn: sqlite3.Connection) -> list[dict]:
    return [
        dict(r)
        for r in conn.execute(
            """SELECT id, title, customer, ticket FROM desk_entries
               WHERE kind='note' AND project=1 AND status='active' ORDER BY title COLLATE NOCASE"""
        )
    ]


def link_choices(conn: sqlite3.Connection, query: str) -> list[dict]:
    """Decision 14b: title contains the text, newest first, at most 10."""
    needle = query.strip().casefold()
    out = []
    for row in conn.execute(
        """SELECT id, kind, title, customer FROM desk_entries
           WHERE kind IN ('note', 'task') ORDER BY modified DESC"""
    ):
        if needle in row["title"].casefold():
            out.append(dict(row))
            if len(out) == 10:
                break
    return out


def notes_with_sketch(conn: sqlite3.Connection, sketch: str) -> list[dict]:
    """Entries that show or link a sketch, newest change first."""
    return [
        dict(row)
        for row in conn.execute(
            """SELECT id, kind, title, date FROM desk_entries
               WHERE instr(body, ?) ORDER BY modified DESC""",
            (f"](sketch:{sketch})",),
        )
    ]


def expired(stamp: str, hours: int = 24) -> str:
    return (datetime.fromisoformat(stamp) - timedelta(hours=hours)).isoformat(
        timespec="milliseconds"
    )
