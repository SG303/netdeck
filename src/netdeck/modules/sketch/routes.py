"""Sketch API (issue #54). Every change of a sketch is revision-checked."""

from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from netdeck.core import Core

from . import store
from .render import preview_png, topology_png
from .style import Style

router = APIRouter(prefix="/api/m/sketch")

UUID = r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$"
# Time stamp or hash are part of the address, so the content behind it never changes. A
# revision is not enough: it can come back with other content after restoring a backup.
IMMUTABLE = {"cache-control": "private, max-age=31536000, immutable"}


def core_of(request: Request) -> Core:
    return request.app.state.core


Ctx = Annotated[Core, Depends(core_of)]
Client = Annotated[str, Field(default="", max_length=64)]


class Sketch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(default="", max_length=300)
    customer: str = Field(default="", max_length=200)
    elements: list[dict] = Field(max_length=20_000)
    app_state: dict = Field(default_factory=dict)
    # Excalidraw file ID -> image name in netdeck, or base64 content of a new image
    files: dict[str, str] = Field(default_factory=dict)
    images: dict[str, str] = Field(default_factory=dict)
    preview: str | None = None
    # One editing session: its first change keeps the state before it as a version.
    session: str = Field(default="", max_length=64)
    client: Client


class Create(Sketch):
    id: str = Field(pattern=UUID)


class Save(Sketch):
    revision: int
    # A change by an agent keeps the state before it under that name.
    agent: bool = False


class Preview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int
    preview: str


class Restore(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    revision: int
    client: Client


class Library(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[dict] = Field(max_length=2000)
    client: Client


def changed(core: Core, sketch: str, client: str, **more) -> None:
    core.broker.publish("sketch.changed", {"id": sketch, "client": client, **more})


@router.get("/entries")
async def entries(
    core: Ctx,
    q: Annotated[str, Query(max_length=300)] = "",
    customer: Annotated[str, Query(max_length=200)] = "",
    limit: Annotated[int, Query(ge=1)] = 10_000,
) -> list[dict]:
    with core.db.read() as conn:
        return store.listing(conn, q, customer, limit)


@router.get("/customers")
async def customers(core: Ctx) -> list[str]:
    rows = core.db.query("SELECT DISTINCT customer FROM sketch_entries WHERE customer != ''")
    return sorted((row["customer"] for row in rows), key=str.casefold)


@router.post("/entries", status_code=201)
async def create(body: Create, core: Ctx) -> dict:
    preview = store.decode_preview(body.preview)
    with core.db.write() as conn:
        scene = store.build_scene(conn, body.elements, body.app_state, body.files, body.images)
        row = store.create(conn, body.id, body.title, body.customer, scene, preview, body.session)
    changed(core, row["id"], body.client, revision=row["revision"])
    return store.brief(row)


@router.get("/entries/{sketch}")
async def entry(sketch: str, core: Ctx) -> dict:
    with core.db.read() as conn:
        # One snapshot for the scene and the types of its images.
        conn.execute("BEGIN")
        return store.public(conn, store.get_row(conn, sketch))


@router.get("/entries/{sketch}/card")
async def card(sketch: str, core: Ctx) -> dict:
    with core.db.read() as conn:
        return store.get_card(conn, sketch)


@router.put("/entries/{sketch}")
async def save(sketch: str, body: Save, core: Ctx) -> dict:
    preview = store.decode_preview(body.preview)
    with core.db.write() as conn:
        row = store.current_row(conn, sketch, body.revision)
        scene = store.build_scene(conn, body.elements, body.app_state, body.files, body.images)
        row = store.save(
            conn,
            row,
            body.title,
            body.customer,
            scene,
            preview,
            body.session,
            "agent" if body.agent else "edit",
        )
    changed(core, sketch, body.client, revision=row["revision"])
    return store.brief(row)


@router.delete("/entries/{sketch}")
async def delete(
    sketch: str, core: Ctx, revision: int, client: Annotated[str, Query(max_length=64)] = ""
) -> dict:
    with core.db.write() as conn:
        store.delete(conn, sketch, revision)
    changed(core, sketch, client, deleted=True)
    return {"deleted": sketch}


@router.get("/entries/{sketch}/versions")
async def versions(sketch: str, core: Ctx) -> list[dict]:
    with core.db.read() as conn:
        return store.versions(conn, sketch)


@router.post("/entries/{sketch}/restore")
async def restore(sketch: str, body: Restore, core: Ctx) -> dict:
    with core.db.write() as conn:
        row = store.restore(conn, store.current_row(conn, sketch, body.revision), body.version)
        result = store.public(conn, row)
    changed(core, sketch, body.client, revision=row["revision"])
    return result


@router.put("/entries/{sketch}/preview")
async def add_preview(sketch: str, body: Preview, core: Ctx) -> dict:
    preview = store.decode_preview(body.preview)
    if preview is None:
        raise HTTPException(422, "Kein lesbares Vorschaubild.")
    with core.db.write() as conn:
        store.add_preview(conn, sketch, body.revision, preview)
    changed(core, sketch, "", revision=body.revision)
    return {"id": sketch, "revision": body.revision}


def _preview(row) -> Response:
    if row is None or row["preview"] is None:
        raise HTTPException(404, "Kein Vorschaubild.")
    return Response(
        row["preview"], media_type=store.preview_type(row["preview"]), headers=IMMUTABLE
    )


@router.get("/entries/{sketch}/preview/{modified}")
async def entry_preview(sketch: str, modified: str, core: Ctx) -> Response:
    return _preview(
        core.db.query_one(
            "SELECT preview FROM sketch_entries WHERE id=? AND modified=?", (sketch, modified)
        )
    )


@router.get("/entries/{sketch}/image")
def entry_image(sketch: str, core: Ctx) -> Response:
    """The current image for MCP, with a topology rendering when needed."""
    with core.db.read() as conn:
        row = store.get_row(conn, sketch)
    if (png := preview_png(row["preview"])) or (png := topology_png(json.loads(row["scene"]))):
        return Response(png, media_type="image/png", headers={"cache-control": "no-store"})
    if row["preview"] is not None:
        raise HTTPException(422, "The saved sketch preview is unreadable. Use sketch_get.")
    raise HTTPException(
        404, "Open the sketch in netdeck to generate its preview, or use sketch_get."
    )


@router.get("/versions/{version}/preview/{saved}")
async def version_preview(version: int, saved: str, core: Ctx) -> Response:
    return _preview(
        core.db.query_one(
            "SELECT preview FROM sketch_versions WHERE id=? AND saved=?", (version, saved)
        )
    )


@router.get("/images/{name}")
async def image(name: str, core: Ctx) -> Response:
    row = core.db.query_one("SELECT type, data FROM sketch_images WHERE name=?", (name,))
    if row is None:
        raise HTTPException(404, "Bild nicht gefunden.")
    # An SVG opened on its own must not run as a page of netdeck.
    lock = {"content-security-policy": "default-src 'none'; sandbox"}
    return Response(row["data"], media_type=row["type"], headers=IMMUTABLE | lock)


@router.get("/library")
async def library(core: Ctx) -> list[dict]:
    with core.db.read() as conn:
        return store.library(conn)


@router.put("/library")
async def save_library(body: Library, core: Ctx) -> dict:
    with core.db.write() as conn:
        store.save_library(conn, body.items)
    core.broker.publish("sketch.library", {"client": body.client})
    return {"saved": len(body.items)}


@router.get("/style")
async def style(core: Ctx) -> dict:
    return core.settings.get("sketch.style") or {}


@router.put("/style")
async def save_style(body: Style, core: Ctx) -> dict:
    core.settings.set("sketch.style", body)
    return body
