"""Desk: linked notes, tasks and a daily note (issue #25)."""

from netdeck.db import Migration, MigrationSet
from netdeck.registry import Module

from .agent import register
from .routes import router
from .store import SCHEMA, TASKS_SCHEMA, index_all
from .transfer import DeskService

MODULE = Module(
    id="desk",
    name="Desk",
    description="Notizen, Tasks und Tagesnotiz",
    icon="note",
    kind="native",
    router=router,
    tools=register,
    service=DeskService,
    migrations=MigrationSet("desk", (Migration(1, SCHEMA), Migration(2, TASKS_SCHEMA, index_all))),
)
