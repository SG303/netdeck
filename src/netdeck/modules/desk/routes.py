"""Desk API (issue #25, notes and tasks). Every mutation is revision-checked."""

from __future__ import annotations

import asyncio
import tempfile
from datetime import date
from datetime import date as DateType
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.background import BackgroundTask

from netdeck.core import Core

from . import board, daily, dashboard, images, lines, store, transfer

router = APIRouter(prefix="/api/m/desk")

DEFAULT_TYPES = ["CHA", "SR"]


def core_of(request: Request) -> Core:
    return request.app.state.core


Ctx = Annotated[Core, Depends(core_of)]
Client = Annotated[str, Field(default="", max_length=64)]


class Fields(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(default="", max_length=300)
    type: str = Field(default="", max_length=60)
    customer: str = Field(default="", max_length=200)
    ticket: str = Field(default="", max_length=100)
    person: str = Field(default="", max_length=200)
    status: str | None = Field(default=None, max_length=20)
    project: bool = False
    in_project: str | None = Field(default=None, max_length=36)
    starred: bool = False
    follow_up: date | None = None
    body: str = Field(default="", max_length=store.BODY_LIMIT)
    client: Client


class Create(Fields):
    kind: Literal["note", "task"] = "note"


class Save(Fields):
    revision: int


class LinePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    line: int = Field(ge=0)
    expected: str = Field(max_length=store.BODY_LIMIT)
    op: Literal["toggle", "star", "date", "text", "line"]
    date: DateType | None = None
    text: str = Field(default="", max_length=store.BODY_LIMIT)
    since: DateType | None = None
    client: Client


class LineAt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    line: int = Field(ge=0)
    expected: str = Field(max_length=store.BODY_LIMIT)
    client: Client


class Move(LineAt):
    target: str | None = Field(default=None, max_length=36)
    day: date | None = None


class Undo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    line: int = Field(ge=0)
    before: str | None = Field(max_length=store.BODY_LIMIT)
    block: str = Field(max_length=store.BODY_LIMIT)
    since: dict[int, date]


class Moved(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entry: str = Field(max_length=36)
    line: int = Field(ge=0)
    block: str = Field(max_length=store.BODY_LIMIT)


class Restore(BaseModel):
    model_config = ConfigDict(extra="forbid")
    day: date | None = None
    undo: Undo
    moved: Moved | None = None
    client: Client


class TaskPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int
    done: bool | None = None
    starred: bool | None = None
    status: Literal["open", "waiting"] | None = None
    follow_up: date | None = None
    title: str | None = Field(default=None, max_length=300)
    client: Client


class NewLine(BaseModel):
    model_config = ConfigDict(extra="forbid")
    heading: int = Field(ge=-1)
    expected: str = Field(default="", max_length=store.BODY_LIMIT)
    text: str = Field(max_length=2000)
    client: Client


class Upload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    image: str


class DeskSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    types: list[Annotated[str, Field(max_length=60)]] = Field(max_length=50)
    vim: bool


def changed(core: Core, entry_id: str, revision: int, client: str) -> None:
    core.broker.publish("desk.changed", {"id": entry_id, "revision": revision, "client": client})


def announce(core: Core, entry_id: str, entry: dict | None, client: str) -> None:
    """Like `changed`, also for a daily note that a change created or emptied."""
    if entry is None:
        data = {"id": entry_id, "deleted": True, "client": client}
    else:
        data = {"id": entry["id"], "revision": entry["revision"], "client": client}
        if entry["date"]:
            data["day"] = entry["date"]
    core.broker.publish("desk.changed", data)


def fields_of(body: Fields) -> dict:
    return body.model_dump(exclude={"client", "revision", "kind"})


@router.get("/entries")
async def entries(
    core: Ctx,
    q: Annotated[str, Query(max_length=500)] = "",
    kind: Literal["", "note", "task", "daily"] = "",
    type: Annotated[str, Query(max_length=60)] = "",
    status: Annotated[str, Query(max_length=20)] = "",
    customer: Annotated[str, Query(max_length=200)] = "",
    project: Annotated[str, Query(max_length=36)] = "",
) -> dict:
    filters = dict(q=q, kind=kind, type=type, status=status, customer=customer, project=project)
    with core.db.read() as conn:
        return store.listing(conn, filters)


@router.post("/entries", status_code=201)
async def create(body: Create, core: Ctx) -> dict:
    with core.db.write() as conn:
        entry = store.create(conn, body.kind, fields_of(body))
    changed(core, entry["id"], entry["revision"], body.client)
    return entry


@router.get("/entries/{entry_id}")
async def load(entry_id: str, core: Ctx) -> dict:
    with core.db.read() as conn:
        return store.detail(conn, entry_id)


@router.put("/entries/{entry_id}")
async def save(entry_id: str, body: Save, core: Ctx) -> dict:
    with core.db.write() as conn:
        entry, stored = store.save(conn, entry_id, body.revision, fields_of(body))
    if stored:
        changed(core, entry_id, entry["revision"], body.client)
    return entry


@router.delete("/entries/{entry_id}")
async def delete(
    entry_id: str,
    core: Ctx,
    revision: int,
    client: Annotated[str, Query(max_length=64)] = "",
) -> dict:
    with core.db.write() as conn:
        members = store.delete(conn, entry_id, revision)
    core.broker.publish("desk.changed", {"id": entry_id, "deleted": True, "client": client})
    for member, member_revision in members:
        changed(core, member, member_revision, client)
    return {"deleted": entry_id}


@router.get("/tasks")
async def task_view(core: Ctx, closed: bool = False) -> dict:
    with core.db.read() as conn:
        return board.overview(conn, date.today(), closed)


@router.post("/entries/{entry_id}/lines")
async def patch_line(entry_id: str, body: LinePatch, core: Ctx) -> dict:
    with core.db.write() as conn:
        entry = board.patch_line(
            conn,
            entry_id,
            body.line,
            body.expected,
            body.op,
            body.date and body.date.isoformat(),
            body.text,
            body.since and body.since.isoformat(),
        )
    changed(core, entry_id, entry["revision"], body.client)
    return entry


@router.post("/entries/{entry_id}/add")
async def add_task(entry_id: str, body: NewLine, core: Ctx) -> dict:
    with core.db.write() as conn:
        entry = board.add_task(conn, entry_id, body.heading, body.expected, body.text)
    changed(core, entry_id, entry["revision"], body.client)
    return entry


@router.post("/entries/{entry_id}/remove")
async def remove_line(entry_id: str, body: LineAt, core: Ctx) -> dict:
    with core.db.write() as conn:
        entry, undo = lines.remove(conn, entry_id, body.line, body.expected)
    announce(core, entry_id, entry, body.client)
    return {"entry": entry, "undo": undo}


@router.post("/entries/{entry_id}/move")
async def move_line(entry_id: str, body: Move, core: Ctx) -> dict:
    with core.db.write() as conn:
        done = lines.move(conn, entry_id, body.line, body.expected, body.target, body.day)
    announce(core, entry_id, done["entry"], body.client)
    announce(core, done["target"]["id"], done["target"], body.client)
    return done


@router.post("/entries/{entry_id}/restore")
async def restore_line(entry_id: str, body: Restore, core: Ctx) -> dict:
    undo = body.undo.model_dump()
    moved = body.moved and body.moved.model_dump()
    with core.db.write() as conn:
        entry, target = lines.restore(conn, entry_id, body.day, undo, moved)
    announce(core, entry_id, entry, body.client)
    if moved:
        announce(core, moved["entry"], target, body.client)
    return {"entry": entry, "target": target}


@router.post("/entries/{entry_id}/promote")
async def promote(entry_id: str, body: LineAt, core: Ctx) -> dict:
    with core.db.write() as conn:
        task, note = board.promote(conn, entry_id, body.line, body.expected)
    changed(core, task["id"], task["revision"], body.client)
    changed(core, entry_id, note["revision"], body.client)
    return {"task": task, "note": note}


@router.patch("/entries/{entry_id}/task")
async def patch_task(entry_id: str, body: TaskPatch, core: Ctx) -> dict:
    waiting = body.status and (
        body.status == "waiting",
        body.follow_up and body.follow_up.isoformat(),
    )
    with core.db.write() as conn:
        entry = board.patch_task(
            conn, entry_id, body.revision, body.done, body.starred, waiting, body.title
        )
    changed(core, entry_id, entry["revision"], body.client)
    return entry


@router.get("/customers")
async def customers(core: Ctx) -> list[str]:
    with core.db.read() as conn:
        return store.customers(conn)


@router.get("/projects")
async def projects(core: Ctx) -> list[dict]:
    with core.db.read() as conn:
        return store.projects(conn)


@router.get("/links")
async def links(core: Ctx, q: Annotated[str, Query(max_length=300)] = "") -> list[dict]:
    with core.db.read() as conn:
        return store.link_choices(conn, q)


@router.get("/sketches/{sketch}/notes")
async def notes_with_sketch(sketch: str, core: Ctx) -> list[dict]:
    with core.db.read() as conn:
        return store.notes_with_sketch(conn, sketch)


@router.post("/images", status_code=201)
async def upload(body: Upload, core: Ctx) -> dict:
    name = await asyncio.to_thread(images.store, core, body.image)
    return {"path": f"images/{name}"}


@router.get("/images/{name}")
async def image(name: str, core: Ctx) -> FileResponse:
    return FileResponse(images.path_of(core, name))


@router.get("/settings")
async def settings(core: Ctx) -> dict:
    types = core.settings.get("desk.types")
    return {
        "types": DEFAULT_TYPES if types is None else types,
        "vim": bool(core.settings.get("desk.vim")),
    }


@router.put("/settings")
async def save_settings(body: DeskSettings, core: Ctx) -> dict:
    types, seen = [], set()
    for name in (store.clean(t) for t in body.types):
        if name and name.casefold() not in seen:
            seen.add(name.casefold())
            types.append(name)
    core.settings.set("desk.types", types)
    core.settings.set("desk.vim", body.vim)
    core.broker.publish("desk.settings")
    return {"types": types, "vim": body.vim}


class DailySave(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str | None = None
    revision: int = 0
    body: str = Field(max_length=store.BODY_LIMIT)
    client: Client


@router.get("/daily/{day}")
async def daily_note(day: date, core: Ctx) -> dict | None:
    with core.db.read() as conn:
        return daily.load(conn, day)


@router.put("/daily/{day}")
async def save_day(day: date, body: DailySave, core: Ctx) -> dict | None:
    with core.db.write() as conn:
        entry = daily.save(conn, day, body.id, body.revision, body.body)
    if entry and entry["revision"] != body.revision:
        core.broker.publish(
            "desk.changed",
            {
                "day": day.isoformat(),
                "id": entry["id"],
                "revision": entry["revision"],
                "client": body.client,
            },
        )
    elif not entry and body.id:
        core.broker.publish("desk.changed", {"id": body.id, "deleted": True, "client": body.client})
    return entry


@router.get("/dashboard")
async def dashboard_view(core: Ctx, summary: bool = False) -> dict:
    with core.db.read() as conn:
        return dashboard.snapshot(conn, date.today(), summary)


class Archive(BaseModel):
    archive: str


class Confirm(BaseModel):
    client: Client


def desk(request: Request) -> transfer.DeskService:
    return request.app.state.services["desk"]


Service = Annotated[transfer.DeskService, Depends(desk)]


@router.post("/import")
async def preview_import(body: Archive, service: Service) -> dict:
    tmp = tempfile.TemporaryDirectory(prefix="netdeck-import-")
    try:
        result = await asyncio.to_thread(
            transfer.preview, service.core, Path(tmp.name), body.archive
        )
        if result["errors"]:
            tmp.cleanup()
            return result
        return result | {"id": service.register("import", tmp)}
    except BaseException:
        tmp.cleanup()
        raise


@router.post("/import/{key}")
async def confirm_import(key: str, body: Confirm, service: Service) -> dict:
    with service.take(key, "import") as folder:
        count = await asyncio.to_thread(transfer.commit, service.core, Path(folder))
    if count:
        service.core.broker.publish("desk.changed", {"imported": count, "client": body.client})
    return {"imported": count}


@router.post("/export")
async def prepare_export(service: Service) -> dict:
    tmp = tempfile.TemporaryDirectory(prefix="netdeck-export-")
    try:
        result = await asyncio.to_thread(transfer.export_zip, service.core, Path(tmp.name))
        return result | {"id": service.register("export", tmp)}
    except BaseException:
        tmp.cleanup()
        raise


@router.get("/export/{key}")
async def download_export(key: str, service: Service) -> FileResponse:
    tmp = service.take(key, "export")
    return FileResponse(
        Path(tmp.name) / "desk.zip",
        filename=f"desk-{date.today()}.zip",
        media_type="application/zip",
        background=BackgroundTask(tmp.cleanup),
    )


@router.delete("/transfer/{key}")
async def cancel_transfer(key: str, service: Service) -> dict:
    service.discard(key)
    return {"cancelled": True}
