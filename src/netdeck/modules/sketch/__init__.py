"""Sketches with Excalidraw, stored locally (issue #54)."""

from netdeck.db import Migration, MigrationSet
from netdeck.registry import Module

from .routes import router
from .store import SCHEMA

MODULE = Module(
    id="sketch",
    name="Skizzen",
    description="Designs und Probleme schnell aufzeichnen",
    icon="sketch",
    kind="native",
    router=router,
    migrations=MigrationSet("sketch", (Migration(1, SCHEMA),)),
)
