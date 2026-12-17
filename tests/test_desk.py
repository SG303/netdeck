"""Stub API of the Desk editor spike."""

import base64
import hashlib
import io

import pytest
from PIL import Image

URL = "/api/m/desk"


def picture(fmt: str) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (4, 3), "navy").save(buf, format=fmt)
    return buf.getvalue()


def upload(client, raw: bytes):
    return client.post(f"{URL}/images", json={"image": base64.b64encode(raw).decode()})


@pytest.mark.parametrize(
    ("fmt", "ext", "mime"),
    [
        ("PNG", "png", "image/png"),
        ("JPEG", "jpg", "image/jpeg"),
        ("WEBP", "webp", "image/webp"),
        ("GIF", "gif", "image/gif"),
    ],
)
def test_images_are_stored_unchanged_under_their_hash(client, fmt, ext, mime):
    raw = picture(fmt)
    response = upload(client, raw)
    assert response.status_code == 201
    path = response.json()["path"]
    assert path == f"images/{hashlib.sha256(raw).hexdigest()}.{ext}"
    served = client.get(f"{URL}/{path}")
    assert served.content == raw
    assert served.headers["content-type"] == mime


def test_other_files_and_oversized_images_are_rejected(client):
    assert upload(client, b"<svg xmlns='http://www.w3.org/2000/svg'/>").status_code == 422
    assert upload(client, picture("BMP")).status_code == 422
    assert client.post(f"{URL}/images", json={"image": "no base64!"}).status_code == 422
    assert upload(client, picture("PNG") + bytes(10 * 1024 * 1024)).status_code == 413
    assert client.get(f"{URL}/images/..%2Fnote.md").status_code == 404
    assert client.get(f"{URL}/images/{'0' * 64}.png").status_code == 404


def test_note_body_is_stored_with_lf_only(client):
    client.put(f"{URL}/note", json={"body": "\ufeff- [ ] sw_core ⭐\r\n\r\n| a | b |\rEnde  "})
    assert client.get(f"{URL}/note").json()["body"] == "- [ ] sw_core ⭐\n\n| a | b |\nEnde  "
