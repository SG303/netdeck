"""Desk ZIP previews. Archive paths are labels only, never filesystem paths."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import json
import shutil
import sqlite3
import stat
import tempfile
import uuid
import zipfile
import zlib
from collections import defaultdict
from pathlib import Path, PureWindowsPath

from fastapi import HTTPException

from netdeck.core import Core

from . import images, markdown, store

MAX_ZIP = 50 * 1024 * 1024
MAX_TOTAL = 250 * 1024 * 1024
MAX_FILES = 5000
MARKER = "desk-format.txt"
VERSION = "desk-format 1"
TTL = 3600
COLUMNS = (*markdown.FIELDS, "body")


class Warnings(list[str]):
    """Bound preview output even when one document repeats a missing link many times."""

    def append(self, message: str) -> None:
        if len(self) < MAX_FILES:
            super().append(message[:500])
        elif len(self) == MAX_FILES:
            super().append("Weitere Hinweise ausgeblendet.")


class DeskService(images.ImageService):
    """Keep one-use previews scoped to this running Desk, including across restores."""

    def __init__(self, core: Core):
        super().__init__(core)
        self.pending: dict[str, tuple[str, tempfile.TemporaryDirectory, asyncio.TimerHandle]] = {}

    def register(self, kind: str, tmp: tempfile.TemporaryDirectory) -> str:
        key = uuid.uuid4().hex
        timer = asyncio.get_running_loop().call_later(TTL, self.discard, key)
        self.pending[key] = (kind, tmp, timer)
        return key

    def take(self, key: str, kind: str) -> tempfile.TemporaryDirectory:
        item = self.pending.get(key)
        if not item or item[0] != kind:
            raise HTTPException(410, "Vorschau abgelaufen. Bitte erneut starten.")
        del self.pending[key]
        item[2].cancel()
        return item[1]

    def discard(self, key: str):
        if item := self.pending.pop(key, None):
            item[2].cancel()
            item[1].cleanup()

    async def stop(self):
        for key in list(self.pending):
            self.discard(key)
        await super().stop()


def export_zip(core: Core, root: Path) -> dict:
    dest = root / "desk.zip"
    warnings = []
    names = set()
    refs = set()
    sketches = set()
    count = 0
    with core.db.read() as conn, zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as archive:
        conn.execute("BEGIN")
        generation = conn.execute("PRAGMA user_version").fetchone()[0]
        archive.writestr(MARKER, VERSION + "\n")
        for row in conn.execute("SELECT * FROM desk_entries ORDER BY created,id"):
            entry = store.public(row)
            if entry["date"]:
                name = f"daily/{entry['date']}.md"
            else:
                slug = markdown.slug(entry["title"])
                name = f"notes/{slug}-{entry['id'][:8]}.md"
                if name in names:
                    name = f"notes/{slug}-{entry['id']}.md"
            names.add(name)
            content = markdown.render(entry).encode()
            if len(content) > store.BODY_LIMIT:
                warnings.append(f"{name}: Markdown-Datei über 1 MB.")
            archive.writestr(name, content)
            refs.update(store.IMAGE_REF.findall(entry["body"]))
            sketches.update(ref for _, ref in store.SKETCH_REF.findall(entry["body"]))
            count += 1
        with core.db.file_swap:
            if generation != core.db.generation:
                raise HTTPException(
                    409, "Daten wurden wiederhergestellt. Bitte erneut exportieren."
                )
            for name in sorted(refs):
                path = core.cfg.files_dir / "desk" / "images" / name
                if not path.is_file():
                    warnings.append(f"Bild fehlt: {name}")
                    continue
                archive.write(path, "images/" + name, zipfile.ZIP_STORED)
        if (
            len(archive.filelist) > MAX_FILES
            or sum(f.file_size for f in archive.filelist) > MAX_TOTAL
        ):
            warnings.append("Importgrenze überschritten (5000 Dateien oder 250 MB entpackt).")
    if dest.stat().st_size > MAX_ZIP:
        warnings.append("Importgrenze überschritten (50 MB ZIP).")
    return {
        "entries": count,
        "images": len(archive.filelist) - count - 1,
        # Only linked: the sketches themselves are not part of the archive.
        "sketches": len(sketches),
        "size": dest.stat().st_size,
        "warnings": warnings,
    }


def validate(archive: zipfile.ZipFile) -> bool:
    files = archive.infolist()
    if len(files) > MAX_FILES or sum(f.file_size for f in files) > MAX_TOTAL:
        raise HTTPException(413, "Maximal 5000 Einträge und 250 MB entpackt.")
    names = set()
    for f in files:
        name = f.orig_filename
        if (
            not name
            or name != f.filename
            or name.startswith("/")
            or "\\" in name
            or ".." in name.split("/")
            or PureWindowsPath(name).drive
            or name in names
            or stat.S_IFMT(f.external_attr >> 16) not in (0, stat.S_IFREG, stat.S_IFDIR)
            or f.flag_bits & 1
            or f.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
        ):
            raise HTTPException(422, "Unsicherer, doppelter oder nicht unterstützter ZIP-Eintrag.")
        names.add(name)
        limit = store.BODY_LIMIT if name.lower().endswith(".md") or name == MARKER else images.LIMIT
        if f.file_size > limit:
            raise HTTPException(413, f"{name}: Datei zu gross.")
    if MARKER not in names:
        return False
    if archive.read(MARKER).strip() != VERSION.encode():
        raise HTTPException(422, "Unbekanntes Desk-Format.")
    return True


def unpack(archive: zipfile.ZipFile, root: Path) -> tuple:
    native = validate(archive)
    warnings, errors = Warnings(), []
    entries = {}
    dates = set()
    pictures = defaultdict(set)
    stamp = store.now()
    for f in archive.infolist():
        name = f.filename
        if f.is_dir() or name == MARKER:
            continue
        if name.lower().endswith(".md"):
            try:
                entry = markdown.parse(name, archive.read(f), stamp, warnings)
                if entry["id"] in entries or entry["date"] in dates:
                    raise ValueError("Doppelte ID oder doppeltes Tagesdatum")
                if entry["date"]:
                    dates.add(entry["date"])
                # Keep metadata for resolving cross-file links, not all uncompressed bodies.
                (root / entry["id"]).write_bytes(entry.pop("body").encode())
                entries[entry["id"]] = (name, entry)
            except (ValueError, HTTPException) as exc:
                errors.append(f"{name}: {exc.detail if isinstance(exc, HTTPException) else exc}")
        elif name.lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".gif")):
            data = archive.read(f)
            ext = images.validate(data)
            filename = f"{hashlib.sha256(data).hexdigest()}.{ext}"
            if native and name != "images/" + filename:
                raise HTTPException(422, f"{name}: Bildname passt nicht zum Inhalt.")
            (root / filename).write_bytes(data)
            pictures[name].add(filename)
            pictures[name.rsplit("/", 1)[-1]].add(filename)
        else:
            warnings.append(f"{name}: Unbekannte Datei ignoriert.")
    return native, entries, pictures, warnings, errors


def existing(conn: sqlite3.Connection, entry: dict) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM desk_entries WHERE id=? OR date=?", (entry["id"], entry["date"])
    ).fetchone()


def preview(core: Core, root: Path, encoded: str) -> dict:
    if len(encoded) > 4 * ((MAX_ZIP + 2) // 3):
        raise HTTPException(413, "ZIP grösser als 50 MB.")
    try:
        raw = base64.b64decode(encoded, validate=True)
        if len(raw) > MAX_ZIP:
            raise HTTPException(413, "ZIP grösser als 50 MB.")
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            native, entries, pictures, warnings, errors = unpack(archive, root)
    except (ValueError, zipfile.BadZipFile, NotImplementedError, EOFError, zlib.error) as exc:
        raise HTTPException(422, "Keine lesbare ZIP-Datei.") from exc

    titles = defaultdict(set)
    projects = set()
    conflicts = []
    identical = 0
    fresh = 0
    refs = set()
    all_refs = set()
    with core.db.read() as conn, (root / "entries").open("w", encoding="utf-8") as out:
        conn.execute("BEGIN")
        generation = conn.execute("PRAGMA user_version").fetchone()[0]
        print(generation, file=out)
        known = set()
        days = set()
        for row in conn.execute("SELECT id,title,project,date FROM desk_entries"):
            known.add(row["id"])
            titles[row["title"].casefold()].add(row["id"])
            if row["project"]:
                projects.add(row["id"])
            if row["date"]:
                days.add(row["date"])
        for key, (_, entry) in entries.items():
            if key not in known and entry["date"] not in days:
                titles[entry["title"].casefold()].add(key)
                if entry["project"]:
                    projects.add(key)
        # Project rows must precede their members for SQLite foreign keys.
        for name, fields in sorted(entries.values(), key=lambda pair: not pair[1]["project"]):
            entry = fields.copy()
            target = entry["in_project"]
            if target and target not in projects:
                warnings.append(f"{name}: Projekt fehlt. Zuordnung entfernt.")
                entry["in_project"] = None
            try:
                entry["body"] = markdown.convert(
                    (root / entry["id"]).read_text(encoding="utf-8"),
                    native,
                    titles,
                    pictures,
                    warnings,
                    name,
                )
            except HTTPException as exc:
                errors.append(f"{name}: {exc.detail}")
                continue
            referenced = set(store.IMAGE_REF.findall(entry["body"]))
            all_refs.update(referenced)
            current = existing(conn, entry)
            if current:
                if all(current[k] == entry[k] for k in COLUMNS):
                    identical += 1
                else:
                    conflicts.append(f"{name}: nicht importiert, abweichender Inhalt.")
                continue
            refs.update(referenced)
            print(json.dumps(entry, ensure_ascii=False), file=out)
            fresh += 1
    for filename in sorted(all_refs):
        if (
            not (root / filename).is_file()
            and not (core.cfg.files_dir / "desk" / "images" / filename).is_file()
        ):
            warnings.append(f"Bild fehlt: {filename}")
    unused = {pic for group in pictures.values() for pic in group} - all_refs
    if unused:
        warnings.append(f"{len(unused)} Bilder ohne Bezug zu Einträgen werden übersprungen.")
    return {
        "native": native,
        "new": fresh,
        "identical": identical,
        "conflicts": conflicts,
        "warnings": warnings,
        "errors": errors,
        "images": sum((root / n).is_file() for n in refs),
    }


def install(conn: sqlite3.Connection, source: Path, dest: Path, created: list[Path], stamp: str):
    if not dest.exists():
        with source.open("rb") as src, dest.open("xb") as dst:
            created.append(dest)
            shutil.copyfileobj(src, dst)
    conn.execute(
        "INSERT OR IGNORE INTO desk_images (name,size,unreferenced_since) VALUES (?,?,?)",
        (source.name, source.stat().st_size, stamp),
    )


def commit(core: Core, root: Path) -> int:
    created = []
    stamp = store.now()
    count = 0
    with core.db.exclusive(), (root / "entries").open(encoding="utf-8") as rows:
        if int(next(rows)) != core.db.generation:
            raise HTTPException(409, "Daten wiederhergestellt. Bitte ZIP erneut prüfen.")
        try:
            with core.db.write() as conn:
                for line in rows:
                    entry = json.loads(line)
                    if existing(conn, entry):
                        raise HTTPException(409, "Neuer Konflikt. Bitte ZIP erneut prüfen.")
                    if (
                        entry["in_project"]
                        and not conn.execute(
                            "SELECT 1 FROM desk_entries WHERE id=? AND project=1",
                            (entry["in_project"],),
                        ).fetchone()
                    ):
                        raise HTTPException(409, "Projekt geändert. Bitte ZIP erneut prüfen.")
                    for filename in set(store.IMAGE_REF.findall(entry["body"])):
                        source = root / filename
                        if source.is_file():
                            install(conn, source, images.folder(core) / filename, created, stamp)
                    conn.execute(
                        f"INSERT INTO desk_entries ({','.join(COLUMNS)}) "
                        f"VALUES ({','.join(':' + k for k in COLUMNS)})",
                        entry,
                    )
                    store.reindex(conn, entry["id"], entry, stamp, store.first_day(entry))
                    count += 1
        except BaseException:
            for path in created:
                path.unlink(missing_ok=True)
            raise
    return count
