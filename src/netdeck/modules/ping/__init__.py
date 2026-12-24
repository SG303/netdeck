"""Ping monitor for migrations: baseline before the change, live view of what is
missing and what is back, Excel protocol afterwards."""

from netdeck.db import Migration, MigrationSet
from netdeck.modules.ping.agent import register
from netdeck.modules.ping.monitor import PingService
from netdeck.modules.ping.routes import router
from netdeck.registry import Module

MIGRATIONS = MigrationSet(
    "ping",
    (
        Migration(
            1,
            """
            CREATE TABLE ping_sessions (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                customer TEXT NOT NULL DEFAULT '',
                interval_s INTEGER NOT NULL,
                timeout_ms INTEGER NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                baseline_at TEXT,
                closed_at TEXT,
                heartbeat_at TEXT,
                exported_at TEXT,
                sound INTEGER NOT NULL DEFAULT 0,
                notify INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE ping_targets (
                id INTEGER PRIMARY KEY,
                session_id INTEGER NOT NULL REFERENCES ping_sessions (id) ON DELETE CASCADE,
                position INTEGER NOT NULL,
                name TEXT NOT NULL DEFAULT '',
                address TEXT NOT NULL,
                port INTEGER,
                resolved_ip TEXT,
                state TEXT NOT NULL DEFAULT 'pending',
                state_since TEXT,
                baseline_state TEXT,
                baseline_at TEXT,
                added_at TEXT NOT NULL,
                added_after_baseline INTEGER NOT NULL DEFAULT 0
            );
            CREATE INDEX ping_targets_session ON ping_targets (session_id, position);
            CREATE TABLE ping_events (
                id INTEGER PRIMARY KEY,
                session_id INTEGER NOT NULL REFERENCES ping_sessions (id) ON DELETE CASCADE,
                target_id INTEGER REFERENCES ping_targets (id) ON DELETE CASCADE,
                kind TEXT NOT NULL,
                ts TEXT NOT NULL,
                old_state TEXT,
                new_state TEXT,
                end_ts TEXT,
                detail TEXT NOT NULL DEFAULT ''
            );
            CREATE INDEX ping_events_session ON ping_events (session_id, ts);
            """,
        ),
    ),
)

MODULE = Module(
    id="ping",
    name="Ping-Monitor",
    description="Zeigt während einer Migration, was fehlt und was wieder da ist.",
    icon="activity",
    kind="native",
    router=router,
    tools=register,
    migrations=MIGRATIONS,
    service=PingService,
)
