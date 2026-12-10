"""Backups: SQLite backup API plus module files, zipped as one snapshot.

A backup is a zip file `netdeck-<UTC timestamp>-<kind>.zip` with
`netdeck.db`, the module data folders under `files/` and `manifest.json`.
The write lock is held while the snapshot is taken, so database and files
belong together. The last `KEEP` backups are kept in every location.
"""

from __future__ import annotations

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


def create_backup(
    db: Database, cfg: Config, kind: str, note: str = "", second_location: str = ""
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
            manifest = {
                "app": "netdeck",
                "version": __version__,
                "created_at": created.isoformat(timespec="seconds"),
                "kind": kind,
                "note": note,
            }
            with zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.write(snapshot, "netdeck.db")
                if cfg.files_dir.exists():
                    for file in sorted(cfg.files_dir.rglob("*")):
                        if file.is_file():
                            zf.write(file, "files/" + file.relative_to(cfg.files_dir).as_posix())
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
    try:
        with zipfile.ZipFile(path) as zf:
            manifest = json.loads(zf.read("manifest.json"))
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
    for info in list_backups(directory):
        if kind is None or info.kind == kind:
            return info
    return None


def restore_backup(db: Database, cfg: Config, path: Path) -> None:
    """Replace the live database and module files with the content of a backup.

    The caller stops all module services first and runs migrations afterwards.
    """
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        try:
            with zipfile.ZipFile(path) as zf:
                names = zf.namelist()
                if "netdeck.db" not in names or "manifest.json" not in names:
                    raise BackupError("Die Datei ist keine netdeck-Sicherung.")
                for member in names:
                    if member.startswith("/") or ".." in Path(member).parts:
                        raise BackupError("Die Sicherung enthält ungültige Pfade.")
                zf.extractall(tmpdir)
        except zipfile.BadZipFile as exc:
            raise BackupError("Die Datei ist keine gültige Sicherung.") from exc
        snapshot = tmpdir / "netdeck.db"
        src = sqlite3.connect(snapshot)
        try:
            ok = src.execute("PRAGMA integrity_check").fetchone()[0]
            if ok != "ok":
                raise BackupError("Die Datenbank in der Sicherung ist beschädigt.")
            with db.exclusive() as writer:
                src.backup(writer)
        finally:
            src.close()
        if cfg.files_dir.exists():
            shutil.rmtree(cfg.files_dir)
        files = tmpdir / "files"
        if files.exists():
            shutil.copytree(files, cfg.files_dir)
        else:
            cfg.files_dir.mkdir(parents=True, exist_ok=True)
    log.info("Restored backup %s", path)


def as_dict(info: BackupInfo) -> dict:
    data = asdict(info)
    data.pop("path")
    return data
