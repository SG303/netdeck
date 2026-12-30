"""Paths and fixed settings."""

from __future__ import annotations

import logging
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)

PORT = 47800
APP_NAME = "netdeck"


def default_data_dir() -> Path:
    override = os.environ.get("NETDECK_DATA_DIR")
    return Path(override) if override else standard_data_dir()


def standard_data_dir() -> Path:
    """%LOCALAPPDATA%\\netdeck on Windows, the XDG data directory elsewhere."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / APP_NAME
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / APP_NAME


@dataclass
class Config:
    """Runtime configuration of one server process."""

    data_dir: Path = field(default_factory=default_data_dir)
    port: int = PORT
    # Development mode: bind to all interfaces and accept extra host names.
    dev: bool = False
    extra_hosts: list[str] = field(default_factory=list)
    # Directory with the built UI; None uses the copy bundled in the package.
    static_dir: Path | None = None

    @property
    def db_path(self) -> Path:
        return self.data_dir / "netdeck.db"

    @property
    def files_dir(self) -> Path:
        """Per-module data folders (part of every backup)."""
        return self.data_dir / "modules"

    @property
    def backup_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def log_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def origin(self) -> str:
        return f"http://localhost:{self.port}"

    @property
    def bind_hosts(self) -> list[str]:
        return ["0.0.0.0"] if self.dev else ["127.0.0.1", "::1"]

    def module_dir(self, module_id: str) -> Path:
        path = self.files_dir / module_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def ensure_dirs(self) -> None:
        for path in (self.data_dir, self.files_dir, self.backup_dir, self.log_dir):
            path.mkdir(parents=True, exist_ok=True)
        if os.name == "posix" and self.data_dir.stat().st_mode & 0o077:
            # Other accounts on this machine have no business here. Windows
            # protects the user profile itself.
            try:
                self.data_dir.chmod(0o700)
            except OSError as exc:
                log.warning("Could not make %s private: %s", self.data_dir, exc)


def bundled_static_dir() -> Path:
    return Path(__file__).parent / "static"
