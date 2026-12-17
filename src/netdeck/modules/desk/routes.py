"""Stub API: one note in a file and content-addressed images. No revisions, no tables."""

import base64
import binascii
import hashlib
import io
import os
import re
import tempfile
import threading
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from PIL import Image
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/m/desk")

LIMIT = 10 * 1024 * 1024
ENCODED_LIMIT = 4 * ((LIMIT + 2) // 3)
IMAGE_NAME = re.compile(r"[0-9a-f]{64}\.(png|jpg|webp|gif)")
# Pillow reports JPEGs with several frames (many phone photos) as MPO.
EXTENSIONS = {"PNG": "png", "JPEG": "jpg", "MPO": "jpg", "WEBP": "webp", "GIF": "gif"}
SAMPLE = Path(__file__).with_name("sample.md")

lock = threading.Lock()


class Note(BaseModel):
    body: str = Field(max_length=1_000_000)


class Upload(BaseModel):
    image: str


def folder(request: Request) -> Path:
    return request.app.state.core.cfg.module_dir("desk")


def publish(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent)
    with os.fdopen(fd, "wb") as file:
        file.write(data)
    os.replace(name, path)


@router.get("/note")
def load(request: Request):
    path = folder(request) / "note.md"
    data = path.read_bytes() if path.exists() else SAMPLE.read_bytes().replace(b"\r\n", b"\n")
    return {"body": data.decode("utf-8")}


@router.put("/note")
def save(request: Request, note: Note):
    body = note.body.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    with lock:
        publish(folder(request) / "note.md", body.encode("utf-8"))
    return {"sha256": hashlib.sha256(body.encode("utf-8")).hexdigest()}


@router.post("/images", status_code=201)
def upload(request: Request, body: Upload):
    if len(body.image) > ENCODED_LIMIT:
        raise HTTPException(413, "Bild grösser als 10 MB.")
    try:
        raw = base64.b64decode(body.image, validate=True)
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
    if len(raw) > LIMIT:
        raise HTTPException(413, "Bild grösser als 10 MB.")
    name = f"{hashlib.sha256(raw).hexdigest()}.{extension}"
    with lock:
        publish(folder(request) / "images" / name, raw)
    return {"path": f"images/{name}"}


@router.get("/images/{name}")
def image(request: Request, name: str):
    path = folder(request) / "images" / name
    if not IMAGE_NAME.fullmatch(name) or not path.is_file():
        raise HTTPException(404, "Bild nicht gefunden.")
    return FileResponse(path)
