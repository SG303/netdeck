"""SQLite access: one writer connection behind a lock, short-lived readers.

Rules (see the architecture in issue #1):
- every write goes through `Database.write()` (single write path, BEGIN IMMEDIATE);
- reads open their own connection, so no connection is shared between threads;
- migrations run before the first request, after a successful backup.
"""

from __future__ import annotations

import logging
import sqlite3
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)

BUSY_TIMEOUT_MS = 5000


@dataclass(frozen=True)
class Migration:
    """One numbered schema step of a module: plain SQL plus an optional hook."""

    version: int
    sql: str = ""
    hook: Callable[[sqlite3.Connection], None] | None = None


@dataclass(frozen=True)
class MigrationSet:
    module: str
    steps: Sequence[Migration] = field(default_factory=tuple)


CORE_MIGRATIONS = MigrationSet(
    "core",
    (
        Migration(
            1,
            """
            CREATE TABLE settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE jobs (
                id INTEGER PRIMARY KEY,
                module TEXT NOT NULL,
                kind TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                finished_at TEXT
            );
            """,
        ),
    ),
)


def connect(path: Path | str, *, shared: bool = False) -> sqlite3.Connection:
    conn = sqlite3.connect(
        path,
        timeout=BUSY_TIMEOUT_MS / 1000,
        isolation_level=None,
        # The writer connection is shared between threads, but only ever used
        # while holding the write lock.
        check_same_thread=not shared,
    )
    conn.row_factory = sqlite3.Row
    conn.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.RLock()
        # Keep Windows directory swaps clear of open photo handles without
        # blocking unrelated writes while reading a file.
        self.file_swap = threading.Lock()
        self.restoring = False
        self._writer = connect(path, shared=True)
        self._writer.execute("PRAGMA journal_mode = WAL")
        self._writer.execute("PRAGMA synchronous = NORMAL")
        # Schema versions live in schema_versions. Reserve the SQLite header
        # counter for invalidating clients across restores and restarts.
        self.generation = self._writer.execute("PRAGMA user_version").fetchone()[0]

    def advance_generation(self) -> None:
        """Called under the writer lock, before committing a restore swap."""
        generation = (
            max(self.generation, self._writer.execute("PRAGMA user_version").fetchone()[0]) + 1
        )
        self._writer.execute(f"PRAGMA user_version = {generation}")
        self.generation = generation

    def close(self) -> None:
        with self._lock:
            self._writer.close()

    @contextmanager
    def write(self) -> Iterator[sqlite3.Connection]:
        """A short write transaction on the single writer connection."""
        with self._lock:
            conn = self._writer
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        conn = connect(self.path)
        try:
            yield conn
        finally:
            conn.close()

    def query(self, sql: str, params: Sequence | dict = ()) -> list[sqlite3.Row]:
        with self.read() as conn:
            return conn.execute(sql, params).fetchall()

    def query_one(self, sql: str, params: Sequence | dict = ()) -> sqlite3.Row | None:
        with self.read() as conn:
            return conn.execute(sql, params).fetchone()

    @contextmanager
    def exclusive(self) -> Iterator[sqlite3.Connection]:
        """Hold the write lock without a transaction (restore uses this)."""
        with self._lock:
            yield self._writer

    def responds(self) -> bool:
        """Read one page on a connection of its own, without waiting for a lock."""
        try:
            conn = sqlite3.connect(f"{self.path.as_uri()}?mode=ro", uri=True, timeout=0.2)
            try:
                conn.execute("SELECT * FROM schema_versions LIMIT 1").fetchone()
            finally:
                conn.close()
        except sqlite3.Error as exc:
            code = getattr(exc, "sqlite_errorcode", 0) & 0xFF
            return code in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)  # busy, not broken
        return True

    # Migrations -------------------------------------------------------------

    def schema_versions(self) -> dict[str, int]:
        with self._lock:
            self._writer.execute(
                "CREATE TABLE IF NOT EXISTS schema_versions "
                "(module TEXT PRIMARY KEY, version INTEGER NOT NULL)"
            )
            rows = self._writer.execute("SELECT module, version FROM schema_versions").fetchall()
        return {row["module"]: row["version"] for row in rows}

    def pending_migrations(self, sets: Sequence[MigrationSet]) -> list[tuple[str, Migration]]:
        current = self.schema_versions()
        pending = []
        for mset in sets:
            have = current.get(mset.module, 0)
            pending.extend((mset.module, step) for step in mset.steps if step.version > have)
        return pending

    def migrate(self, sets: Sequence[MigrationSet]) -> int:
        """Apply all pending steps; each step runs in its own transaction."""
        pending = self.pending_migrations(sets)
        for module, step in pending:
            log.info("Migrating %s to version %d", module, step.version)
            with self.write() as conn:
                for statement in _split_sql(step.sql):
                    conn.execute(statement)
                if step.hook:
                    step.hook(conn)
                conn.execute(
                    "INSERT INTO schema_versions (module, version) VALUES (?, ?) "
                    "ON CONFLICT (module) DO UPDATE SET version = excluded.version",
                    (module, step.version),
                )
        return len(pending)


def newer_modules(versions: dict[str, int], sets: Sequence[MigrationSet]) -> list[str]:
    """Modules whose tables a newer netdeck has changed.

    Modules this version does not know are no reason to refuse: nobody here reads
    their tables, and they may come from a module that no longer exists.
    """
    known = {s.module: max((step.version for step in s.steps), default=0) for s in sets}
    return [m for m, version in versions.items() if m in known and version > known[m]]


def _split_sql(sql: str) -> list[str]:
    """Split a migration script into statements (executescript would commit)."""
    statements, buffer = [], ""
    for part in sql.split(";"):
        buffer += part + ";"
        if sqlite3.complete_statement(buffer):
            if buffer.strip(" \n\t;"):
                statements.append(buffer.strip())
            buffer = ""
    if buffer.strip(" \n\t;"):
        statements.append(buffer.strip())
    return statements
