"""Bounded JSON imports and immutable, metadata-free local survey images."""

import base64
import binascii
import contextlib
import hashlib
import io
import os
import tempfile
from datetime import UTC, datetime
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .inventory import Key

LIMIT = 20 * 1024 * 1024
ENCODED_LIMIT = 4 * ((LIMIT + 2) // 3)


class Photo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: str = Field(max_length=240)
    caption: str = Field(default="", max_length=2000)
    rotation: Literal[0, 90, 180, 270] = 0
    approved: bool = False
    position: int = Field(default=0, ge=0, le=1000000000)


class Upload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: Key
    target: str = Field(max_length=240)
    image: str = Field(max_length=ENCODED_LIMIT)
    revision: int
    generation: int


def guard(db, generation):
    if db.restoring or generation is not None and generation != db.generation:
        raise HTTPException(409, "Datenbestand wurde gewechselt. Aufnahme neu laden.")


def optimize(encoded):
    from PIL import Image, ImageOps

    try:
        raw = base64.b64decode(encoded, validate=True)
        if len(raw) > LIMIT:
            raise HTTPException(413, "Bild grösser als 20 MiB.")
        with Image.open(io.BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as original:
            if original.width * original.height > 50_000_000:
                raise HTTPException(413, "Bild grösser als 50 Megapixel.")
            if getattr(original, "is_animated", False):
                raise HTTPException(422, "Bitte ein Einzelbild auswählen.")
            original.thumbnail((2560, 2560), Image.Resampling.LANCZOS)
            upright = ImageOps.exif_transpose(original)
            # A fresh canvas carries no EXIF, GPS, XMP, comments or colour profiles.
            image = Image.new("RGB", upright.size, "white")
            if upright.has_transparency_data:
                rgba = upright.convert("RGBA")
                image.paste(rgba, mask=rgba.getchannel("A"))
            else:
                image.paste(upright.convert("RGB"))
            buf = io.BytesIO()
            image.save(buf, format="JPEG", quality=85, optimize=True)
            return buf.getvalue()
    except (ValueError, OSError, Image.DecompressionBombError, SyntaxError, binascii.Error) as exc:
        raise HTTPException(422, "Kein lesbares Einzelbild (JPEG, PNG oder WebP).") from exc


def check_target(target, lib, data):
    if target == "project":
        return
    kind, _, key = target.partition(":")
    if kind == "object" and key in data["objects"] or kind == "site" and key in data["sites"]:
        return
    if kind == "topic" and key in lib.topics:
        return
    if kind == "question":
        context, _, qid = key.partition(":")
        q = lib.questions.get(qid)
        if q and (
            context == "project"
            and q["scope"] != "object"
            or context in data["sites"]
            and q["scope"] == "site"
            or context in data["objects"]
            and q.get("object_type") == data["objects"][context]["kind"]
        ):
            return
    raise ValueError("Ungültige Bildzuordnung.")


def read(conn, project):
    return {
        r["id"]: dict(
            target=r["target"],
            rotation=r["rotation"],
            approved=bool(r["approved"]),
            position=r["position"],
            caption=r["caption"],
        )
        for r in conn.execute(
            "SELECT * FROM survey_photos WHERE project=? ORDER BY rowid", (project,)
        )
    }


def update(conn, project, items):
    for key, item in items.items():
        if item is None:
            conn.execute("DELETE FROM survey_photos WHERE project=? AND id=?", (project, key))
        else:
            conn.execute(
                """UPDATE survey_photos SET target=?,caption=?,rotation=?,approved=?,position=?
                        WHERE project=? AND id=?""",
                (
                    item.target,
                    item.caption,
                    item.rotation,
                    item.approved,
                    item.position,
                    project,
                    key,
                ),
            )


def publish(core, project, upload):
    db = core.db
    image = optimize(upload.image)
    digest = hashlib.sha256(image).hexdigest()
    # Staging is on the same volume, outside the directory included in backups.
    with tempfile.TemporaryDirectory(dir=core.cfg.data_dir) as folder:
        staged = os.path.join(folder, "image.jpg")
        with open(staged, "wb") as stream:
            stream.write(image)
        with db.write() as conn:
            guard(db, upload.generation)
            revision = conn.execute(
                """UPDATE survey_projects SET revision=revision+1,updated=?
                WHERE id=? AND revision=? RETURNING revision""",
                (datetime.now(UTC).isoformat(), project, upload.revision),
            ).fetchone()
            if (
                not revision
                or conn.execute(
                    "SELECT 1 FROM survey_photos WHERE project=? AND id=?", (project, upload.id)
                ).fetchone()
            ):
                raise HTTPException(409, "Aufnahme wurde zwischenzeitlich geändert.")
            position = conn.execute(
                """SELECT coalesce(max(position),-1)+1 FROM survey_photos
                   WHERE project=? AND target=?""",
                (project, upload.target),
            ).fetchone()[0]
            photo = Photo(target=upload.target, position=position)
            dest = core.cfg.module_dir("survey") / (digest + ".jpg")
            if not dest.exists():
                os.replace(staged, dest)
            conn.execute(
                "INSERT INTO survey_photos VALUES (?,?,?,?,?,?,?,?)",
                (project, upload.id, digest, upload.target, "", 0, False, position),
            )
    return dict(revision=revision[0], photo=photo)


def collect(core):
    """Only remove content when no reference in any assessment remains."""
    with core.db.exclusive() as conn:
        used = {
            r[0]
            for r in conn.execute(
                "SELECT digest FROM survey_photos UNION SELECT digest FROM survey_version_photos"
            )
        }
        for path in (core.cfg.files_dir / "survey").glob("*.jpg"):
            if (
                len(path.stem) == 64
                and set(path.stem) <= set("0123456789abcdef")
                and path.stem not in used
            ):
                # Retry at next startup if another process holds the file.
                with contextlib.suppress(OSError):
                    path.unlink()


class PhotoService:
    def __init__(self, core):
        self.core = core

    async def start(self):
        collect(self.core)

    async def stop(self):
        pass
