"""Desk images: stored byte-identical, named by their SHA-256 (decisions 20 and 21)."""

from __future__ import annotations

import asyncio
import base64
import binascii
import contextlib
import hashlib
import io
import logging
import os
import re
import tempfile
from pathlib import Path

from fastapi import HTTPException

from netdeck.core import Core

from .store import IMAGE_NAME, expired, now, refresh_image

log = logging.getLogger(__name__)

LIMIT = 10 * 1024 * 1024
ENCODED_LIMIT = 4 * ((LIMIT + 2) // 3)
# Pillow reports JPEGs with several frames (many phone photos) as MPO.
EXTENSIONS = {"PNG": "png", "JPEG": "jpg", "MPO": "jpg", "WEBP": "webp", "GIF": "gif"}
NAME = re.compile(IMAGE_NAME)
DAY_S = 24 * 3600


def folder(core: Core) -> Path:
    path = core.cfg.module_dir("desk") / "images"
    path.mkdir(exist_ok=True)
    return path


def decode(encoded: str) -> tuple[bytes, str]:
    """The raw bytes and the file extension of the real format."""
    if len(encoded) > ENCODED_LIMIT:
        raise HTTPException(413, "Bild grösser als 10 MB.")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise HTTPException(422, "Kein lesbares Bild.") from exc
    return raw, validate(raw)


def validate(raw: bytes) -> str:
    from PIL import Image

    try:
        if len(raw) > LIMIT:
            raise HTTPException(413, "Bild grösser als 10 MB.")
        with Image.open(io.BytesIO(raw), formats=["PNG", "JPEG", "WEBP", "GIF"]) as image:
            extension = EXTENSIONS[image.format or ""]
            image.verify()
    except (
        ValueError,
        KeyError,
        OSError,
        SyntaxError,
        Image.DecompressionBombError,
        binascii.Error,
    ) as exc:
        raise HTTPException(422, "Kein lesbares Bild (PNG, JPEG, WebP oder GIF).") from exc
    return extension


def store(core: Core, encoded: str) -> str:
    """Install the file and its row together under the write lock; returns the name."""
    raw, extension = decode(encoded)
    name = f"{hashlib.sha256(raw).hexdigest()}.{extension}"
    dest = folder(core) / name
    # Staged on the same volume, outside the folders that backups include.
    with tempfile.TemporaryDirectory(dir=core.cfg.data_dir) as tmp:
        staged = Path(tmp) / name
        staged.write_bytes(raw)
        with core.db.write() as conn:
            if not dest.is_file():
                os.replace(staged, dest)
            conn.execute(
                "INSERT INTO desk_images (name, size, unreferenced_since) VALUES (?,?,?) "
                "ON CONFLICT (name) DO NOTHING",
                (name, len(raw), now()),
            )
            # An upload of a pending hash starts its 24 h again.
            conn.execute("UPDATE desk_images SET unreferenced_since=NULL WHERE name=?", (name,))
            refresh_image(conn, name, now())
    return name


def path_of(core: Core, name: str) -> Path:
    path = core.cfg.files_dir / "desk" / "images" / name
    if not NAME.fullmatch(name) or not path.is_file():
        raise HTTPException(404, "Bild nicht gefunden.")
    return path


def collect(core: Core, stamp: str | None = None) -> int:
    """Delete images unreferenced for 24 h, under the exclusive database lock."""
    stamp = stamp or now()
    images = core.cfg.files_dir / "desk" / "images"
    removed = 0
    with core.db.exclusive() as conn:
        rows = conn.execute(
            """SELECT name FROM desk_images WHERE unreferenced_since <= ?
               AND NOT EXISTS (SELECT 1 FROM desk_image_refs r WHERE r.image = name)""",
            (expired(stamp),),
        ).fetchall()
        for (name,) in rows:
            try:
                (images / name).unlink(missing_ok=True)
            except OSError:
                continue  # Retried at the next run if another process holds the file.
            conn.execute("DELETE FROM desk_images WHERE name=?", (name,))
            removed += 1
        # Files without a row are left over from an interrupted upload.
        known = {r[0] for r in conn.execute("SELECT name FROM desk_images")}
        if images.is_dir():
            for path in images.iterdir():
                if NAME.fullmatch(path.name) and path.name not in known:
                    with contextlib.suppress(OSError):
                        path.unlink()
                        removed += 1
    return removed


class ImageService:
    """Runs the image clean-up at start-up and then once a day."""

    def __init__(self, core: Core) -> None:
        self.core = core
        self.task: asyncio.Task | None = None

    async def start(self) -> None:
        collect(self.core)
        self.task = asyncio.create_task(self.loop(), name="desk-images")

    async def loop(self) -> None:
        while True:
            await asyncio.sleep(DAY_S)
            try:
                await asyncio.to_thread(collect, self.core)
            except Exception:
                log.exception("Desk image clean-up failed")

    async def stop(self) -> None:
        if self.task:
            self.task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self.task
