"""Sketches (issue #54, stage 1): saving, versions, images, search, library, backup."""

from __future__ import annotations

import base64
import io
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from PIL import Image

from conftest import make_client
from netdeck.modules.sketch import store

API = "/api/m/sketch"
URL = f"{API}/entries"


def b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


def picture(color="red", kind="PNG", size=(2, 2)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, kind)
    return out.getvalue()


def box(name="a", x=0):
    return {"id": name, "type": "rectangle", "x": x, "y": 0}


def text(value, name="t"):
    return {"id": name, "type": "text", "text": value, "originalText": value}


def shot(file="f1"):
    return {"id": f"i-{file}", "type": "image", "fileId": file}


def create(http, *elements, **fields):
    body = {"id": str(uuid.uuid4()), "session": "s1", "elements": list(elements or [box()])}
    response = http.post(URL, json=body | fields)
    assert response.status_code == 201, response.text
    return response.json()


def save(http, sketch, *elements, **fields):
    body = {
        "title": sketch["title"],
        "customer": sketch["customer"],
        "revision": sketch["revision"],
        "session": "s1",
        "elements": list(elements),
    }
    return http.put(f"{URL}/{sketch['id']}", json=body | fields)


def saved(http, sketch, *elements, **fields):
    response = save(http, sketch, *elements, **fields)
    assert response.status_code == 200, response.text
    return response.json()


def get(http, sketch):
    return http.get(f"{URL}/{sketch['id']}").json()


def versions(http, sketch):
    return http.get(f"{URL}/{sketch['id']}/versions").json()


def restore(http, sketch, version):
    return http.post(
        f"{URL}/{sketch['id']}/restore",
        json={"version": version["id"], "revision": sketch["revision"]},
    )


def remove(http, sketch):
    return http.request(
        "DELETE", f"{URL}/{sketch['id']}", params={"revision": sketch["revision"]}, json={}
    )


def found(http, **params):
    return [item["title"] for item in http.get(URL, params=params).json()]


def image_names(client):
    return {r[0] for r in client.app.state.core.db.query("SELECT name FROM sketch_images")}


def test_a_sketch_keeps_its_elements_and_only_the_drawing_part_of_the_editor_state(client):
    sketch = create(
        client,
        box() | {"customData": {"x": [1, None, "ü"]}},
        title="  Core   Umbau ",
        app_state={"viewBackgroundColor": "#fff", "gridSize": 20, "zoom": {"value": 3}},
    )
    loaded = get(client, sketch)
    assert loaded["title"] == "Core Umbau"
    assert loaded["scene"]["elements"] == [box() | {"customData": {"x": [1, None, "ü"]}}]
    assert loaded["scene"]["appState"] == {"viewBackgroundColor": "#fff", "gridSize": 20}


def test_outdated_revisions_change_nothing(client):
    sketch = create(client, box())
    newer = saved(client, sketch, box("b"))
    assert save(client, sketch, box("c")).status_code == 409
    assert restore(client, sketch, {"id": 1}).status_code == 409
    assert remove(client, sketch).status_code == 409
    assert get(client, sketch)["revision"] == newer["revision"] == 2
    assert get(client, sketch)["scene"]["elements"] == [box("b")]
    assert client.post(URL, json={"id": sketch["id"], "elements": []}).status_code == 409


def test_search_finds_title_customer_and_text_of_shapes(client):
    create(client, text("Core-Switch 192.0.2.1"), title="Rechenzentrum", customer="Beispiel AG")
    # Wrapped inside its shape: the search still finds the phrase.
    wrapped = {"id": "w", "type": "text", "text": "Fire\nwall", "originalText": "Firewall"}
    create(client, wrapped, title="Übersicht", customer="Muster GmbH")
    assert found(client, q="core-switch") == ["Rechenzentrum"]
    assert found(client, q="192.0.2.1 beispiel") == ["Rechenzentrum"]
    assert found(client, q="FIREWALL") == ["Übersicht"]
    assert found(client, q="übersicht") == ["Übersicht"]
    assert found(client, q="100%") == []
    assert found(client, customer="Muster GmbH") == ["Übersicht"]
    assert client.get(f"{API}/customers").json() == ["Beispiel AG", "Muster GmbH"]


def test_newest_change_comes_first_and_carries_its_preview(client):
    first = create(client, title="Alt", preview=b64(picture("blue", "WEBP")))
    create(client, title="Neu")
    assert found(client) == ["Neu", "Alt"]
    first = saved(client, first, box("b"), preview=b64(picture("green")))
    assert found(client) == ["Alt", "Neu"]
    assert found(client, limit=1) == ["Alt"]
    assert client.get(f"{URL}/{first['id']}/card").json() == client.get(URL).json()[0]
    assert client.get(f"{URL}/{uuid.uuid4()}/card").status_code == 404
    item = client.get(URL).json()[0]
    assert item["preview"] and not client.get(URL).json()[1]["preview"]
    shown = client.get(f"{URL}/{first['id']}/preview/{item['modified']}")
    assert shown.content == picture("green") and shown.headers["content-type"] == "image/png"
    # A save without a preview must not leave the old one behind.
    saved(client, first, box("c"))
    assert not client.get(URL).json()[0]["preview"]
    assert client.get(f"{URL}/{first['id']}/preview/{item['modified']}").status_code == 404


def test_each_editing_session_keeps_the_state_before_it(client):
    sketch = create(client, box("a"))
    sketch = saved(client, sketch, box("b"))
    assert versions(client, sketch) == []
    # Renaming in a new session is no drawing and keeps nothing yet.
    sketch = saved(client, sketch, box("b"), session="s2", title="Neu")
    assert versions(client, sketch) == []
    sketch = saved(client, sketch, box("c"), session="s2")
    sketch = saved(client, sketch, box("d"), session="s2")
    assert [v["reason"] for v in versions(client, sketch)] == ["edit"]

    restored = restore(client, sketch, versions(client, sketch)[0]).json()
    assert restored["scene"]["elements"] == [box("b")]
    assert restored["title"] == "Neu"


def test_a_long_pause_starts_a_new_session(client):
    sketch = create(client, box("a"))
    before = (datetime.now(UTC) - store.PAUSE - timedelta(minutes=1)).isoformat()
    with client.app.state.core.db.write() as conn:
        conn.execute("UPDATE sketch_entries SET modified=?", (before,))
    sketch = saved(client, sketch, box("b"))
    assert [v["saved"] for v in versions(client, sketch)] == [before]


def test_restoring_can_be_undone(client):
    sketch = create(client, box("a"))
    sketch = saved(client, sketch, box("b"), session="s2")
    sketch = restore(client, sketch, versions(client, sketch)[0]).json()
    assert sketch["scene"]["elements"] == [box("a")]
    latest = versions(client, sketch)[0]
    assert latest["reason"] == "restore"
    sketch = restore(client, sketch, latest).json()
    assert sketch["scene"]["elements"] == [box("b")]
    # Going back and forth does not fill the list with copies.
    assert len(versions(client, sketch)) == 2
    assert restore(client, sketch, {"id": 999}).status_code == 404


def test_ten_versions_remain(client):
    sketch = create(client, box("0"))
    for i in range(1, 14):
        sketch = saved(client, sketch, box(str(i)), session=f"s{i}")
    kept = versions(client, sketch)
    assert len(kept) == 10
    oldest = restore(client, sketch, kept[-1]).json()
    assert oldest["scene"]["elements"] == [box("3")]


def test_images_are_stored_once_unchanged_and_leave_with_their_last_use(client):
    raw, svg = picture(), b'<svg xmlns="http://www.w3.org/2000/svg"><script>1</script></svg>'
    sketch = create(client, shot("f1"), shot("f2"), images={"f1": b64(raw), "f2": b64(svg)})
    other = create(client, shot("x"), images={"x": b64(raw), "unused": b64(picture("blue"))})
    assert len(image_names(client)) == 2
    files = get(client, sketch)["scene"]["files"]
    assert files["f1"]["type"] == "image/png" and files["f2"]["type"] == "image/svg+xml"
    assert client.get(f"{API}/images/{files['f1']['name']}").content == raw
    drawn = client.get(f"{API}/images/{files['f2']['name']}")
    assert drawn.content == svg
    assert "sandbox" in drawn.headers.get_list("content-security-policy")[0]

    # Known images are named, not sent again.
    sketch = saved(client, sketch, shot("f1"), box(), files=sketch["files"])
    assert get(client, sketch)["scene"]["files"]["f1"]["name"] == files["f1"]["name"]
    assert image_names(client) == {files["f1"]["name"]}  # f2 left with its last use

    # A version still needs its image.
    sketch = saved(client, sketch, box(), session="s2")
    remove(client, other)
    assert image_names(client) == {files["f1"]["name"]}
    back = restore(client, sketch, versions(client, sketch)[0]).json()
    assert back["scene"]["files"]["f1"]["name"] == files["f1"]["name"]
    remove(client, back)
    assert image_names(client) == set()


@pytest.mark.parametrize(
    ("fields", "status"),
    [
        ({"images": {"f1": b64(b"no picture")}}, 422),
        ({"images": {"f1": "%%%"}}, 422),
        ({"images": {"f1": b64(b"x" * (store.IMAGE_LIMIT + 3))}}, 413),
        ({"files": {"f1": "0" * 64}}, 422),
        ({"preview": b64(b"<svg></svg>")}, 422),
    ],
)
def test_a_refused_save_leaves_the_sketch_as_it_was(client, fields, status):
    sketch = create(client, box())
    assert save(client, sketch, shot(), **fields).status_code == status
    assert get(client, sketch)["scene"]["elements"] == [box()]
    assert image_names(client) == set()


def test_deleting_removes_versions_and_reports_it(client, monkeypatch):
    sketch = create(client, box("a"))
    sketch = saved(client, sketch, box("b"), session="s2")
    seen = []
    monkeypatch.setattr(
        client.app.state.core.broker, "publish", lambda topic, data=None: seen.append((topic, data))
    )
    assert remove(client, sketch).status_code == 200
    assert ("sketch.changed", {"id": sketch["id"], "client": "", "deleted": True}) in seen
    assert client.get(f"{URL}/{sketch['id']}").status_code == 404
    assert client.get(f"{URL}/{sketch['id']}/versions").status_code == 404
    db = client.app.state.core.db
    assert db.query_one("SELECT count(*) FROM sketch_versions")[0] == 0


def test_sketches_versions_images_and_library_survive_restart_and_restore(cfg, fake_network):
    icon = {"id": "own", "status": "unpublished", "elements": [box()], "created": 1}
    with make_client(cfg) as http:
        assert http.get(f"{API}/library").json() == []
        sketch = create(http, shot(), images={"f1": b64(picture())}, preview=b64(picture("blue")))
        sketch = saved(http, sketch, shot(), text("neu"), files=sketch["files"], session="s2")
        http.put(f"{API}/library", json={"items": [icon]})
        expected = get(http, sketch), versions(http, sketch)
    with make_client(cfg) as http:
        assert (get(http, sketch), versions(http, sketch)) == expected
        name = http.post("/api/backups", json={}).json()["name"]
        remove(http, sketch)
        http.put(f"{API}/library", json={"items": []})
        assert image_names(http) == set()
        assert http.post("/api/backups/restore", json={"name": name}).status_code == 200
        assert (get(http, sketch), versions(http, sketch)) == expected
        image = expected[0]["scene"]["files"]["f1"]["name"]
        assert http.get(f"{API}/images/{image}").content == picture()
        assert http.get(f"{API}/library").json() == [icon]
