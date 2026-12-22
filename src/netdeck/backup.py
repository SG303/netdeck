"""Backups: SQLite backup API plus module files, zipped as one snapshot.

A backup is a zip file `netdeck-<UTC timestamp>-<kind>.zip` with
`netdeck.db`, the module data folders under `files/` and `manifest.json`.
The write lock is held while the snapshot is taken, so database and files
belong together. The last `KEEP` backups are kept in every location.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import os
import re
import shutil
import sqlite3
import tempfile
import zipfile
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from netdeck import __version__
from netdeck.config import Config
from netdeck.db import Database

log = logging.getLogger(__name__)

KEEP = 14
KINDS = ("daily", "migration", "manual", "restore")
_NAME = re.compile(r"^netdeck-(\d{8}T\d{6}\d{0,6}Z)-([a-z]+)\.zip$")


class BackupError(Exception):
    pass


@dataclass
class BackupInfo:
    name: str
    path: str
    created_at: str
    kind: str
    note: str
    size: int
    incomplete: bool = False


def is_onedrive_path(path: str | os.PathLike[str]) -> bool:
    """True if the path lies inside a folder that OneDrive synchronises."""
    text = str(path)
    lowered = _normalise(text)
    for var in ("OneDrive", "OneDriveCommercial", "OneDriveConsumer"):
        root = os.environ.get(var)
        if root:
            root_n = _normalise(root)
            if lowered == root_n or lowered.startswith(root_n + "/"):
                return True
    parts = [p for p in re.split(r"[\\/]+", text) if p]
    return any(p.lower().startswith("onedrive") for p in parts)


def _normalise(path: str) -> str:
    return re.sub(r"[\\/]+", "/", path).rstrip("/").lower()


def check_location(path: str) -> Path:
    """Validate a second backup location; raises BackupError with a German message."""
    if not path.strip():
        raise BackupError("Bitte einen Ordner angeben.")
    if is_onedrive_path(path):
        raise BackupError(
            "Dieser Ordner wird mit OneDrive synchronisiert, Kundendaten würden den "
            "Laptop verlassen. Wähle einen lokalen Ordner."
        )
    target = Path(path).expanduser()
    if not target.is_absolute():
        raise BackupError("Bitte einen vollständigen Pfad angeben, zum Beispiel D:\\Backups.")
    try:
        target.mkdir(parents=True, exist_ok=True)
        probe = target / ".netdeck-write-test"
        probe.write_bytes(b"")
        probe.unlink()
    except OSError as exc:
        raise BackupError(f"In diesen Ordner kann netdeck nicht schreiben ({exc}).") from exc
    return target


def _stamp(now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    return now.strftime("%Y%m%dT%H%M%S%fZ")


def _missing_photos(conn: sqlite3.Connection, files: Path) -> set[Path]:
    """Cross-check the database, including versions no longer in the working set."""
    missing = set()
    for table in ("survey_photos", "survey_version_photos"):
        if not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone():
            continue  # Older schema, including pre-migration backups.
        for (digest,) in conn.execute(f"SELECT DISTINCT digest FROM {table}"):
            if not isinstance(digest, str) or not re.fullmatch("[a-f0-9]{64}", digest):
                raise BackupError("Ungültiger Fotoverweis in der Sicherung.")
            relative = Path("survey") / f"{digest}.jpg"
            if not (files / relative).is_file():
                missing.add(relative)
    return missing


def create_backup(
    db: Database,
    cfg: Config,
    kind: str,
    note: str = "",
    second_location: str = "",
    *,
    recovery: Path | None = None,
) -> BackupInfo:
    if kind not in KINDS:
        raise ValueError(kind)
    cfg.backup_dir.mkdir(parents=True, exist_ok=True)
    created = datetime.now(UTC)
    name = f"netdeck-{_stamp(created)}-{kind}.zip"
    target = cfg.backup_dir / name
    tmp_zip = target.with_suffix(".zip.part")
    with tempfile.TemporaryDirectory(dir=cfg.backup_dir) as tmp:
        snapshot = Path(tmp) / "netdeck.db"
        with db.exclusive() as writer:
            dest = sqlite3.connect(snapshot)
            try:
                writer.backup(dest)
            finally:
                dest.close()
            # Pin immutable content by hard link while references are stable.
            # Mutable and cross-filesystem files need an independent copy.
            files = {}
            for file in sorted(cfg.files_dir.rglob("*")):
                if not file.is_file():
                    continue
                rel = file.relative_to(cfg.files_dir)
                copy = Path(tmp) / "files" / rel
                copy.parent.mkdir(parents=True, exist_ok=True)
                if re.fullmatch(r"[0-9a-f]{64}\.(?:jpg|png|webp|gif)", file.name):
                    try:
                        os.link(file, copy)
                    except OSError:
                        shutil.copyfile(file, copy)
                else:
                    shutil.copyfile(file, copy)
                files["files/" + rel.as_posix()] = copy
        with contextlib.closing(sqlite3.connect(snapshot)) as conn:
            missing = _missing_photos(conn, Path(tmp) / "files")
        if missing and (kind != "restore" or recovery is None):
            raise BackupError("Ein lokal gespeichertes Foto der Bestandesaufnahme fehlt.")
        # A safety copy must preserve the entire available live state. A verified
        # incoming archive may already contain the missing, content-addressed photo.
        unavailable = []
        for relative in sorted(missing):
            member = "files/" + relative.as_posix()
            if recovery is not None and (recovery / relative).is_file():
                files[member] = recovery / relative
            else:
                unavailable.append(member)
        if unavailable:
            log.warning("Pre-restore snapshot is missing %d local photos", len(unavailable))
        manifest = {
            "app": "netdeck",
            "version": __version__,
            "created_at": created.isoformat(timespec="seconds"),
            "kind": kind,
            "note": note,
            "files": list(files),
        }
        if unavailable:
            manifest["missing_files"] = unavailable
        with zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(snapshot, "netdeck.db")
            for member, file in files.items():
                stored = file.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".gif"}
                zf.write(file, member, compress_type=zipfile.ZIP_STORED if stored else None)
            zf.writestr("manifest.json", json.dumps(manifest, indent=2))
    tmp_zip.replace(target)
    prune(cfg.backup_dir)
    if second_location:
        try:
            dest_dir = check_location(second_location)
            shutil.copy2(target, dest_dir / name)
            prune(dest_dir)
        except (BackupError, OSError) as exc:
            log.warning("Copy to the second backup location failed: %s", exc)
    log.info("Backup created: %s", target)
    return _info(target)


def _info(path: Path) -> BackupInfo:
    match = _NAME.match(path.name)
    kind = match.group(2) if match else "unknown"
    note, created = "", ""
    incomplete = False
    try:
        with zipfile.ZipFile(path) as zf:
            manifest = json.loads(zf.read("manifest.json"))
        incomplete = bool(manifest.get("missing_files"))
        note = manifest.get("note", "")
        created = manifest.get("created_at", "")
    except OSError, KeyError, ValueError, zipfile.BadZipFile:
        pass
    return BackupInfo(
        name=path.name,
        path=str(path),
        created_at=created,
        kind=kind,
        note=note,
        size=path.stat().st_size,
        incomplete=incomplete,
    )


def list_backups(directory: Path) -> list[BackupInfo]:
    if not directory.exists():
        return []
    files = sorted(
        (p for p in directory.iterdir() if _NAME.match(p.name)),
        key=lambda p: p.name,
        reverse=True,
    )
    return [_info(p) for p in files]


def prune(directory: Path, keep: int = KEEP) -> None:
    files = sorted((p for p in directory.iterdir() if _NAME.match(p.name)), key=lambda p: p.name)
    for old in files[:-keep] if keep else files:
        try:
            old.unlink()
        except OSError as exc:
            log.warning("Could not remove old backup %s: %s", old, exc)


def latest(directory: Path, kind: str | None = None) -> BackupInfo | None:
    if not directory.exists():
        return None
    names = (m for m in map(_NAME.match, os.listdir(directory)) if m)
    for match in sorted(names, key=lambda m: m.string, reverse=True):
        if kind is None or match.group(2) == kind:
            info = _info(directory / match.string)
            if not info.incomplete:
                return info
    return None


def _copy_database(source: Path, writer: sqlite3.Connection) -> None:
    conn = sqlite3.connect(source)
    try:
        conn.backup(writer)
    finally:
        conn.close()


def recover_restore(db: Database, cfg: Config) -> None:
    """Rollback an interrupted file swap before opening the app to readers."""
    journal = cfg.data_dir / ".restore-pending"
    if not journal.is_dir():
        # A completed swap may have been interrupted during cleanup.
        shutil.rmtree(cfg.data_dir / ".restore-done", ignore_errors=True)
        return
    with db.exclusive() as writer:
        _copy_database(journal / "old.db", writer)
        previous = journal / "old-files"
        if previous.exists():
            if cfg.files_dir.exists():
                cfg.files_dir.rename(journal / "discard")
            previous.rename(cfg.files_dir)
        db.advance_generation()
        journal.rename(done := cfg.data_dir / ".restore-done")
    shutil.rmtree(done, ignore_errors=True)


def _publish_restore(db: Database, cfg: Config, staged: Path) -> None:
    """A durable rollback directory covers both swaps, including process interruption."""
    journal = cfg.data_dir / ".restore-pending"
    done = cfg.data_dir / ".restore-done"
    with db.file_swap, db.exclusive() as writer:
        if done.exists():
            shutil.rmtree(done)
        cfg.files_dir.mkdir(parents=True, exist_ok=True)
        previous = staged / "rollback"
        previous.mkdir()
        old = sqlite3.connect(previous / "old.db")
        try:
            writer.backup(old)
        finally:
            old.close()
        previous.rename(journal)
        try:
            cfg.files_dir.rename(journal / "old-files")
            (staged / "files").rename(cfg.files_dir)
            _copy_database(staged / "netdeck.db", writer)
            db.advance_generation()
            journal.rename(done)
        except BaseException:
            recover_restore(db, cfg)
            raise
        shutil.rmtree(done, ignore_errors=True)


def restore_backup(db: Database, cfg: Config, path: Path) -> None:
    """Verify the complete backup before publishing on the live filesystem."""
    with tempfile.TemporaryDirectory(dir=cfg.data_dir) as tmp:
        tmpdir = Path(tmp)
        try:
            with zipfile.ZipFile(path) as zf:
                names = zf.namelist()
                if "netdeck.db" not in names or "manifest.json" not in names:
                    raise BackupError("Die Datei ist keine netdeck-Sicherung.")
                for member in names:
                    if (
                        member.startswith("/")
                        or ".." in Path(member).parts
                        or "\\" in member
                        or ":" in member
                        or member not in {"netdeck.db", "manifest.json"}
                        and not member.startswith("files/")
                    ):
                        raise BackupError("Die Sicherung enthält ungültige Pfade.")
                manifest = json.loads(zf.read("manifest.json"))
                if (
                    not isinstance(manifest, dict)
                    or len(names) != len(set(names))
                    or "files" in manifest
                    and sorted(manifest["files"])
                    != sorted(n for n in names if n.startswith("files/"))
                ):
                    raise BackupError("Dateiliste der Sicherung ist unvollständig.")
                if manifest.get("missing_files"):
                    raise BackupError(
                        "Sicherheitskopie unvollständig. Lokale Fotos fehlten bereits."
                    )
                zf.extractall(tmpdir)
            files = tmpdir / "files"
            files.mkdir(exist_ok=True)
            for file in files.rglob("*.jpg"):
                if re.fullmatch("[a-f0-9]{64}", file.stem):
                    with file.open("rb") as stream:
                        if hashlib.file_digest(stream, "sha256").hexdigest() != file.stem:
                            raise BackupError("Bildinhalt der Sicherung ist beschädigt.")
            src = sqlite3.connect(tmpdir / "netdeck.db")
            try:
                if _missing_photos(src, files):
                    raise BackupError("Ein Foto der Bestandesaufnahme fehlt in der Sicherung.")
                if src.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise BackupError("Die Datenbank in der Sicherung ist beschädigt.")
            finally:
                src.close()
            create_backup(
                db, cfg, "restore", f"vor Wiederherstellung von {path.name}", recovery=files
            )
            _publish_restore(db, cfg, tmpdir)
        except (zipfile.BadZipFile, sqlite3.Error, OSError, ValueError, TypeError) as exc:
            raise BackupError("Sicherung konnte nicht wiederhergestellt werden.") from exc
    log.info("Restored backup %s", path)


def as_dict(info: BackupInfo) -> dict:
    data = asdict(info)
    data.pop("path")
    return data
