"""Backups: SQLite backup API plus module files, zipped as one snapshot.

A backup is a zip file `netdeck-<UTC timestamp>-<kind>.zip` with
`netdeck.db`, the module data folders under `files/` and `manifest.json`.
The write lock is held while the snapshot is taken, so database and files
belong together. Every copy is checked before it counts. The last `KEEP` daily
backups and the last `KEEP` others are kept in every location, so that copies
made by hand never push out the daily ones.

`backup-status.json` in the data directory holds the last failure and the state
of the second location. It is no setting, because restoring a backup must not
bring back an old state.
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
import threading
import zipfile
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from netdeck import __version__
from netdeck.config import Config
from netdeck.db import Database, MigrationSet, newer_modules

log = logging.getLogger(__name__)

KEEP = 14
STATUS_FILE = "backup-status.json"
# Setting with the version that last used the database.
VERSION_KEY = "core.version"
KINDS = ("daily", "migration", "manual", "restore")
_NAME = re.compile(r"^netdeck-(\d{8}T\d{6}\d{0,6}Z)-([a-z]+)\.zip$")


_status_lock = threading.Lock()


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
    # A safety copy of a database that was already damaged; it cannot be restored.
    damaged: bool = False
    # Older versions did not check the copy.
    checked: bool = False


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


# Status ------------------------------------------------------------------------


def _read_status(cfg: Config) -> dict:
    try:
        data = json.loads((cfg.data_dir / STATUS_FILE).read_text(encoding="utf-8"))
    except OSError, ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _update_status(cfg: Config, **changes: dict | None) -> None:
    """A failing disk may fail here as well; that must not hide the first error."""
    path = cfg.data_dir / STATUS_FILE
    with _status_lock:
        try:
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(_read_status(cfg) | changes, indent=2), encoding="utf-8")
            os.replace(tmp, path)
        except OSError as exc:
            log.warning("Could not save the backup status: %s", exc)


def status(cfg: Config, second_location: str) -> dict:
    """The last failure since the last good backup, and the state of the second location."""
    data = _read_status(cfg)
    second = data.get("second")
    if not second_location or not second or second.get("location") != second_location:
        second = None
    return {"failed": data.get("failed"), "second": second}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def create_backup(
    db: Database,
    cfg: Config,
    kind: str,
    note: str = "",
    second_location: str = "",
    *,
    recovery: Path | None = None,
) -> BackupInfo:
    """Create and check a backup; a failure is noted for the settings page."""
    try:
        info = _create(db, cfg, kind, note, recovery)
    except Exception as exc:
        if isinstance(exc, (OSError, sqlite3.Error)):
            error = BackupError(f"Die Sicherung ist fehlgeschlagen: {exc}")
        else:
            error = exc
        _update_status(cfg, failed={"at": _now(), "kind": kind, "message": str(error)})
        if error is exc:
            raise
        raise error from exc
    _update_status(cfg, failed=None)
    if second_location:
        _copy_to_second(cfg, Path(info.path), second_location)
    return info


def _copy_to_second(cfg: Config, source: Path, location: str) -> None:
    previous = _read_status(cfg).get("second") or {}
    copied_at = previous.get("copied_at") if previous.get("location") == location else None
    state = {"location": location, "copied_at": copied_at, "failed_at": None, "message": ""}
    try:
        directory = check_location(location)
        part = directory / f"{source.name}.part"
        try:
            shutil.copy2(source, part)
            part.replace(directory / source.name)
        except OSError:
            with contextlib.suppress(OSError):
                part.unlink(missing_ok=True)
            raise
        state["copied_at"] = _now()
        prune(directory)
    except (BackupError, OSError) as exc:
        log.warning("Copy to the second backup location failed: %s", exc)
        state |= {"failed_at": _now(), "message": str(exc)}
    _update_status(cfg, second=state)


def _damaged(conn: sqlite3.Connection) -> bool:
    try:
        return conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
    except sqlite3.DatabaseError:
        return True


def _create(
    db: Database,
    cfg: Config,
    kind: str,
    note: str,
    recovery: Path | None,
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
            damaged = _damaged(conn)
            if damaged and kind != "restore":
                raise BackupError(
                    "Die Datenbank ist beschädigt. Stelle eine frühere Sicherung wieder her."
                )
            # Before a restore, keep what is left of a damaged database: refusing the
            # copy would block the way back to a good one.
            missing = set() if damaged else _missing_photos(conn, Path(tmp) / "files")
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
            "checked": not damaged,
        }
        if damaged:
            manifest["damaged"] = True
        if unavailable:
            manifest["missing_files"] = unavailable
        try:
            with zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.write(snapshot, "netdeck.db")
                for member, file in files.items():
                    stored = file.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".gif"}
                    zf.write(file, member, compress_type=zipfile.ZIP_STORED if stored else None)
                zf.writestr("manifest.json", json.dumps(manifest, indent=2))
            with zipfile.ZipFile(tmp_zip) as zf:
                if zf.testzip() is not None:
                    raise BackupError("Die Sicherung liess sich nicht fehlerfrei zurücklesen.")
        except BaseException:
            with contextlib.suppress(OSError):
                tmp_zip.unlink(missing_ok=True)
            raise
    tmp_zip.replace(target)
    prune(cfg.backup_dir)
    log.info("Backup created: %s", target)
    return _info(target)


def _info(path: Path) -> BackupInfo:
    match = _NAME.match(path.name)
    kind = match.group(2) if match else "unknown"
    note, created = "", ""
    incomplete = damaged = checked = False
    try:
        with zipfile.ZipFile(path) as zf:
            manifest = json.loads(zf.read("manifest.json"))
        incomplete = bool(manifest.get("missing_files"))
        damaged = bool(manifest.get("damaged"))
        checked = bool(manifest.get("checked"))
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
        damaged=damaged,
        checked=checked,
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
    names = [p for p in directory.iterdir() if _NAME.match(p.name)]
    files = sorted(names, key=lambda p: p.name, reverse=True)
    daily = [p for p in files if p.name.endswith("-daily.zip")]
    others = [p for p in files if not p.name.endswith("-daily.zip")]
    for old in daily[keep:] + others[keep:]:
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
            if not info.incomplete and not info.damaged:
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


def _refuse_newer(conn: sqlite3.Connection, sets: Sequence[MigrationSet], made_by: str) -> None:
    """netdeck could not start again with a database it does not understand."""
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "schema_versions" not in tables:
        return
    if not newer_modules(dict(conn.execute("SELECT module, version FROM schema_versions")), sets):
        return
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (VERSION_KEY,)).fetchone()
    version = json.loads(row[0]) if row else made_by
    raise BackupError(
        f"Die Sicherung stammt von netdeck {version}, das ist neuer als {__version__}. "
        "Aktualisiere netdeck zuerst."
    )


def restore_backup(db: Database, cfg: Config, path: Path, sets: Sequence[MigrationSet]) -> None:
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
                if manifest.get("damaged"):
                    raise BackupError(
                        "Sicherheitskopie einer beschädigten Datenbank, nicht wiederherstellbar."
                    )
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
                if _damaged(src):
                    raise BackupError("Die Datenbank in der Sicherung ist beschädigt.")
                _refuse_newer(src, sets, manifest.get("version", ""))
                if _missing_photos(src, files):
                    raise BackupError("Ein Foto der Bestandesaufnahme fehlt in der Sicherung.")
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
