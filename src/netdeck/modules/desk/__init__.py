"""Throwaway stub behind the Desk editor spike (issue #25, stage 0). Not for main."""

from netdeck.registry import Module

from .routes import router

MODULE = Module(
    id="desk",
    name="Desk",
    icon="note",
    kind="native",
    description="Editor-Prototyp für Notizen, Tasks und Tagesnotiz.",
    router=router,
)
