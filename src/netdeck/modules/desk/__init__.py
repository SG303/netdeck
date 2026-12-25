"""Desk: linked notes, tasks and a daily note (issue #25)."""

from netdeck.db import Migration, MigrationSet
from netdeck.registry import Module

from .agent import register
from .routes import router
from .store import DATES_SCHEMA, SCHEMA, TASKS_SCHEMA, index_all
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
    # The hook of the last step builds the task index with the current columns.
    migrations=MigrationSet(
        "desk",
        (Migration(1, SCHEMA), Migration(2, TASKS_SCHEMA), Migration(3, DATES_SCHEMA, index_all)),
    ),
)
