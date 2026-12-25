"""Sketch storage: the scene is Excalidraw JSON, images and previews are blobs.

Everything a sketch needs is in the database, so one save is one transaction and a
backup is complete by itself. Images are named by the SHA-256 of their unchanged
bytes, shared between sketches and versions, and removed with the last reference.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import io
import json
import sqlite3
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException

SCHEMA = """
CREATE TABLE sketch_entries (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    customer TEXT NOT NULL,
    scene TEXT NOT NULL,
    search TEXT NOT NULL,
    preview BLOB,
    session TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1,
    created TEXT NOT NULL,
    modified TEXT NOT NULL
);
CREATE INDEX sketch_entries_modified ON sketch_entries(modified);
CREATE TABLE sketch_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sketch TEXT NOT NULL REFERENCES sketch_entries(id) ON DELETE CASCADE,
    scene TEXT NOT NULL,
    preview BLOB,
    reason TEXT NOT NULL CHECK (reason IN ('edit', 'restore', 'agent')),
    saved TEXT NOT NULL
);
CREATE INDEX sketch_versions_sketch ON sketch_versions(sketch);
CREATE TABLE sketch_images (
    name TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    data BLOB NOT NULL
);
CREATE TABLE sketch_image_refs (
    sketch TEXT NOT NULL REFERENCES sketch_entries(id) ON DELETE CASCADE,
    version INTEGER REFERENCES sketch_versions(id) ON DELETE CASCADE,
    image TEXT NOT NULL REFERENCES sketch_images(name)
);
CREATE INDEX sketch_image_refs_sketch ON sketch_image_refs(sketch);
CREATE INDEX sketch_image_refs_version ON sketch_image_refs(version);
CREATE INDEX sketch_image_refs_image ON sketch_image_refs(image);
CREATE TABLE sketch_library (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    items TEXT NOT NULL
);
"""

VERSIONS = 10
# A pause this long starts a new editing session, also in a tab that stays open.
PAUSE = timedelta(minutes=30)
SCENE_LIMIT = 20_000_000
IMAGE_LIMIT = 10 * 1024 * 1024
PREVIEW_LIMIT = 1024 * 1024
LIBRARY_LIMIT = 10_000_000
# The part of the editor state that belongs to the drawing, not to the window.
APP_STATE = ("viewBackgroundColor", "gridModeEnabled", "gridSize", "gridStep")
SVG = "image/svg+xml"
FORMATS = {
    "PNG": "image/png",
    "JPEG": "image/jpeg",
    "MPO": "image/jpeg",
    "WEBP": "image/webp",
    "GIF": "image/gif",
    "BMP": "image/bmp",
    "ICO": "image/x-icon",
    "AVIF": "image/avif",
}
CHANGED = "Diese Skizze wurde anderswo geändert."


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def clean(text: str) -> str:
    return " ".join(text.split())


def dumps(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def get_row(conn: sqlite3.Connection, sketch: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM sketch_entries WHERE id=?", (sketch,)).fetchone()
    if row is None:
        raise HTTPException(404, "Skizze nicht gefunden.")
    return row


def current_row(conn: sqlite3.Connection, sketch: str, revision: int) -> sqlite3.Row:
    row = get_row(conn, sketch)
    if row["revision"] != revision:
        raise HTTPException(409, CHANGED)
    return row


# Images and previews ----------------------------------------------------------


def _decode(encoded: str, limit: int, too_large: str) -> bytes:
    if len(encoded) > 4 * ((limit + 2) // 3):
        raise HTTPException(413, too_large)
    try:
        return base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise HTTPException(422, "Kein lesbares Bild.") from exc


def image_type(raw: bytes) -> str:
    """The real format, whatever the browser calls it."""
    from PIL import Image

    head = raw[:4096].decode("utf-8", errors="ignore").lstrip("\ufeff \t\r\n")
    if head.startswith("<") and "<svg" in head:
        return SVG
    try:
        with Image.open(io.BytesIO(raw), formats=[f for f in FORMATS if f != "MPO"]) as image:
            found = FORMATS[image.format or ""]
            image.verify()
    except (ValueError, KeyError, OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, "Kein lesbares Bild.") from exc
    return found


def store_image(conn: sqlite3.Connection, encoded: str) -> str:
    raw = _decode(encoded, IMAGE_LIMIT, "Bild grösser als 10 MB.")
    name = hashlib.sha256(raw).hexdigest()
    if not conn.execute("SELECT 1 FROM sketch_images WHERE name=?", (name,)).fetchone():
        conn.execute("INSERT INTO sketch_images VALUES (?,?,?)", (name, image_type(raw), raw))
    return name


def decode_preview(encoded: str | None) -> bytes | None:
    if not encoded:
        return None
    raw = _decode(encoded, PREVIEW_LIMIT, "Vorschaubild zu gross.")
    preview_type(raw)
    return raw


def preview_type(raw: bytes) -> str:
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):  # browsers without a WebP encoder
        return "image/png"
    raise HTTPException(422, "Kein lesbares Vorschaubild.")


def collect(conn: sqlite3.Connection) -> None:
    conn.execute(
        "DELETE FROM sketch_images "
        "WHERE NOT EXISTS (SELECT 1 FROM sketch_image_refs WHERE image = name)"
    )


def _refer(conn: sqlite3.Connection, sketch: str, version: int | None, scene: str) -> None:
    conn.execute("DELETE FROM sketch_image_refs WHERE sketch=? AND version IS ?", (sketch, version))
    conn.executemany(
        "INSERT INTO sketch_image_refs VALUES (?,?,?)",
        [(sketch, version, name) for name in set(json.loads(scene)["files"].values())],
    )


# Scenes -----------------------------------------------------------------------


def build_scene(
    conn: sqlite3.Connection,
    elements: list[dict],
    app_state: dict,
    files: dict[str, str],
    images: dict[str, str],
) -> str:
    """The stored scene. `files` names images netdeck has, `images` brings new ones."""
    used = {str(e.get("fileId")) for e in elements if e.get("type") == "image"}
    known = {}
    for file, name in files.items():
        if file in used and file not in images:
            if not conn.execute("SELECT 1 FROM sketch_images WHERE name=?", (name,)).fetchone():
                raise HTTPException(422, "Ein Bild der Skizze fehlt.")
            known[file] = name
    known |= {file: store_image(conn, data) for file, data in images.items() if file in used}
    scene = dumps(
        {
            "elements": elements,
            "appState": {k: app_state[k] for k in APP_STATE if k in app_state},
            "files": known,
        }
    )
    if len(scene) > SCENE_LIMIT:
        raise HTTPException(413, "Skizze zu gross.")
    return scene


def search_text(title: str, customer: str, scene: str) -> str:
    parts = [title, customer]
    for element in json.loads(scene)["elements"]:
        # originalText has no line breaks from wrapping inside a shape.
        for key in ("originalText", "text", "name", "link"):
            if isinstance(value := element.get(key), str):
                parts.append(value)
                if key == "originalText":
                    break
    return clean("\n".join(parts)).casefold()


def public(conn: sqlite3.Connection, row: sqlite3.Row) -> dict:
    scene = json.loads(row["scene"])
    types = dict(
        conn.execute(
            "SELECT name, type FROM sketch_images JOIN sketch_image_refs ON image = name "
            "WHERE sketch=? AND version IS NULL",
            (row["id"],),
        ).fetchall()
    )
    scene["files"] = {
        file: {"name": name, "type": types[name]} for file, name in scene["files"].items()
    }
    return brief(row) | {"scene": scene, "preview": row["preview"] is not None}


def brief(row: sqlite3.Row) -> dict:
    """Answer to a save: the stored state without the drawing the browser already has."""
    return {k: row[k] for k in ("id", "title", "customer", "revision", "created", "modified")} | {
        "files": json.loads(row["scene"])["files"]
    }


# Entries ----------------------------------------------------------------------


CARD = """id, title, customer, revision, modified, preview IS NOT NULL AS preview,
    EXISTS (SELECT 1 FROM sketch_image_refs r
            WHERE r.sketch = e.id AND r.version IS NULL) AS images"""


def card(row: sqlite3.Row) -> dict:
    """What a list or a note shows of a sketch."""
    return dict(row) | {"preview": bool(row["preview"]), "images": bool(row["images"])}


def get_card(conn: sqlite3.Connection, sketch: str) -> dict:
    row = conn.execute(f"SELECT {CARD} FROM sketch_entries e WHERE id=?", (sketch,)).fetchone()
    if row is None:
        raise HTTPException(404, "Skizze nicht gefunden.")
    return card(row)


def listing(conn: sqlite3.Connection, query: str, customer: str, limit: int) -> list[dict]:
    where, params = ["1"], []
    for word in query.casefold().split():
        where.append("instr(search, ?)")
        params.append(word)
    if customer:
        where.append("customer = ?")
        params.append(customer)
    rows = conn.execute(
        f"SELECT {CARD} FROM sketch_entries e WHERE {' AND '.join(where)} "
        "ORDER BY modified DESC, id LIMIT ?",
        [*params, limit],
    ).fetchall()
    return [card(row) for row in rows]


def create(
    conn: sqlite3.Connection,
    sketch: str,
    title: str,
    customer: str,
    scene: str,
    preview: bytes | None,
    session: str,
) -> sqlite3.Row:
    if conn.execute("SELECT 1 FROM sketch_entries WHERE id=?", (sketch,)).fetchone():
        raise HTTPException(409, CHANGED)
    title, customer, stamp = clean(title), clean(customer), now()
    conn.execute(
        "INSERT INTO sketch_entries "
        "(id, title, customer, scene, search, preview, session, created, modified) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (
            sketch,
            title,
            customer,
            scene,
            search_text(title, customer, scene),
            preview,
            session,
            stamp,
            stamp,
        ),
    )
    _refer(conn, sketch, None, scene)
    return get_row(conn, sketch)


def save(
    conn: sqlite3.Connection,
    row: sqlite3.Row,
    title: str,
    customer: str,
    scene: str,
    preview: bytes | None,
    session: str,
    reason: str = "edit",
) -> sqlite3.Row:
    idle = datetime.now(UTC) - datetime.fromisoformat(row["modified"]) > PAUSE
    if scene != row["scene"]:
        if session != row["session"] or idle:
            keep(conn, row, reason)
    else:
        # A new title is no drawing: the next change still starts the session.
        session = row["session"]
    title, customer = clean(title), clean(customer)
    conn.execute(
        "UPDATE sketch_entries SET title=?, customer=?, scene=?, search=?, preview=?, session=?, "
        "revision=revision+1, modified=? WHERE id=?",
        (
            title,
            customer,
            scene,
            search_text(title, customer, scene),
            preview,
            session,
            now(),
            row["id"],
        ),
    )
    _refer(conn, row["id"], None, scene)
    collect(conn)
    return get_row(conn, row["id"])


def add_preview(conn: sqlite3.Connection, sketch: str, revision: int, preview: bytes) -> None:
    """The picture of a state that was saved without one. It is no change of the sketch."""
    current_row(conn, sketch, revision)
    conn.execute("UPDATE sketch_entries SET preview=? WHERE id=?", (preview, sketch))


def delete(conn: sqlite3.Connection, sketch: str, revision: int) -> None:
    current_row(conn, sketch, revision)
    conn.execute("DELETE FROM sketch_entries WHERE id=?", (sketch,))
    collect(conn)


# Versions ---------------------------------------------------------------------


def keep(conn: sqlite3.Connection, row: sqlite3.Row, reason: str) -> None:
    """Remember the state in `row` before it changes; the newest VERSIONS remain."""
    conn.execute(
        "DELETE FROM sketch_versions WHERE sketch=? AND scene=?", (row["id"], row["scene"])
    )
    version = conn.execute(
        "INSERT INTO sketch_versions (sketch, scene, preview, reason, saved) VALUES (?,?,?,?,?)",
        (row["id"], row["scene"], row["preview"], reason, row["modified"]),
    ).lastrowid
    _refer(conn, row["id"], version, row["scene"])
    conn.execute(
        "DELETE FROM sketch_versions WHERE sketch=? AND id NOT IN "
        "(SELECT id FROM sketch_versions WHERE sketch=? ORDER BY id DESC LIMIT ?)",
        (row["id"], row["id"], VERSIONS),
    )


def versions(conn: sqlite3.Connection, sketch: str) -> list[dict]:
    get_row(conn, sketch)
    rows = conn.execute(
        "SELECT id, reason, saved, preview IS NOT NULL AS preview, EXISTS "
        "(SELECT 1 FROM sketch_image_refs r WHERE r.version = v.id) AS images "
        "FROM sketch_versions v WHERE sketch=? ORDER BY id DESC",
        (sketch,),
    ).fetchall()
    return [
        dict(row) | {"preview": bool(row["preview"]), "images": bool(row["images"])} for row in rows
    ]


def restore(conn: sqlite3.Connection, row: sqlite3.Row, version: int) -> sqlite3.Row:
    """Bring back a version; the state it replaces becomes a version itself."""
    old = conn.execute(
        "SELECT scene, preview FROM sketch_versions WHERE id=? AND sketch=?", (version, row["id"])
    ).fetchone()
    if old is None:
        raise HTTPException(404, "Diesen Stand gibt es nicht mehr.")
    keep(conn, row, "restore")
    conn.execute(
        "UPDATE sketch_entries SET scene=?, search=?, preview=?, session='', "
        "revision=revision+1, modified=? WHERE id=?",
        (
            old["scene"],
            search_text(row["title"], row["customer"], old["scene"]),
            old["preview"],
            now(),
            row["id"],
        ),
    )
    _refer(conn, row["id"], None, old["scene"])
    collect(conn)
    return get_row(conn, row["id"])


# Personal library -------------------------------------------------------------


def library(conn: sqlite3.Connection) -> list[dict]:
    row = conn.execute("SELECT items FROM sketch_library").fetchone()
    return json.loads(row["items"]) if row else []


def save_library(conn: sqlite3.Connection, items: list[dict]) -> None:
    text = dumps(items)
    if len(text) > LIBRARY_LIMIT:
        raise HTTPException(413, "Bibliothek zu gross.")
    conn.execute(
        "INSERT INTO sketch_library VALUES (1, ?) "
        "ON CONFLICT (id) DO UPDATE SET items = excluded.items",
        (text,),
    )
