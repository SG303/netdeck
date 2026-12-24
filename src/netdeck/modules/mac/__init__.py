"""Offline MAC address comparison and migration reports."""

from netdeck.db import Migration, MigrationSet
from netdeck.registry import Module

from .agent import register
from .routes import router

MODULE = Module(
    id="mac",
    name="MAC-Abgleich",
    icon="network",
    kind="native",
    description="MAC-Tabellen vergleichen und Switch-Migrationen dokumentieren.",
    router=router,
    tools=register,
    migrations=MigrationSet(
        "mac",
        (
            Migration(
                1,
                """
    CREATE TABLE mac_plans (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        customer TEXT NOT NULL,
        day TEXT NOT NULL,
        status TEXT NOT NULL,
        data TEXT NOT NULL,
        revision INTEGER NOT NULL DEFAULT 1,
        frozen TEXT
    );
    """,
            ),
        ),
    ),
)
