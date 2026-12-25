"""Desk notes (issue #25, stage 1): entries, revisions, projects, search, images."""

from __future__ import annotations

import base64
import hashlib
import io
import zipfile
from datetime import UTC, datetime, timedelta

import pytest
from PIL import Image

from netdeck.modules.desk import images, store

URL = "/api/m/desk/entries"


def create(http, **fields):
    response = http.post(URL, json=fields)
    assert response.status_code == 201, response.text
    return response.json()


def save(http, entry, **changes):
    fields = {k: entry[k] for k in store.COLUMNS} | changes
    return http.put(f"{URL}/{entry['id']}", json={"revision": entry["revision"], **fields})


def remove(http, entry_id, **params):
    return http.request("DELETE", f"{URL}/{entry_id}", params=params, json={})


def search(client, q, **filters):
    return client.get(URL, params={"q": q, **filters}).json()


def titles(result):
    return [item["title"] for item in result["items"]]


@pytest.fixture
def events(client, monkeypatch):
    seen = []
    broker = client.app.state.core.broker
    original = broker.publish
    monkeypatch.setattr(
        broker,
        "publish",
        lambda topic, data=None: (seen.append((topic, data)), original(topic, data)),
    )
    return seen


def last(events):
    """The newest Desk event; the daily backup may publish in between."""
    return [data for topic, data in events if topic == "desk.changed"][-1]


def png(color="red", size=(2, 2)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    return buf.getvalue()


def upload(client, raw):
    return client.post("/api/m/desk/images", json={"image": base64.b64encode(raw).decode()})


def test_note_lifecycle_with_revisions_and_events(client, events):
    note = create(client, title="  ", body="\ufeffEins\r\nZwei\rDrei", client="tab-a")
    assert note["title"] == "Ohne Titel" and note["kind"] == "note"
    assert note["body"] == "Eins\nZwei\nDrei" and note["status"] == "active"
    assert last(events) == {"id": note["id"], "revision": 1, "client": "tab-a"}

    # Viewing never writes; a save without changes keeps the revision.
    assert client.get(f"{URL}/{note['id']}").json()["modified"] == note["modified"]
    same = save(client, note).json()
    assert same["revision"] == 1 and same["modified"] == note["modified"]

    saved = save(client, note, title="Core-Wechsel", customer="KNT", client="tab-a").json()
    assert saved["revision"] == 2 and saved["modified"] > note["modified"]
    assert last(events) == {"id": note["id"], "revision": 2, "client": "tab-a"}

    # A stale revision is refused for saves and deletes.
    stale = save(client, note, body="alt")
    assert stale.status_code == 409 and stale.json()["detail"] == store.CHANGED
    assert remove(client, note["id"], revision=1).status_code == 409

    deleted = remove(client, note["id"], revision=2, client="tab-b")
    assert deleted.is_success
    assert last(events) == {"id": note["id"], "deleted": True, "client": "tab-b"}
    assert client.get(f"{URL}/{note['id']}").status_code == 404


def test_fields_are_validated(client):
    note = create(client, title="Status", type="SR")
    assert save(client, note, status="waiting").status_code == 422
    assert save(client, note, status="closed").json()["status"] == "closed"
    assert client.post(URL, json={"kind": "daily"}).status_code == 422
    assert client.post(URL, json={"title": "x", "unknown": 1}).status_code == 422
    big = "x" * (store.BODY_LIMIT - 1) + "ä"
    assert client.post(URL, json={"body": big}).status_code == 413


def test_project_membership(client, events):
    project = create(client, title="Core-Wechsel Nord", project=True, customer="KNT")
    other = create(client, title="Gastnetz", project=True)
    call = create(client, title="Call Betrieb", in_project=project["id"])
    assert call["in_project"] == project["id"]
    assert [p["title"] for p in client.get("/api/m/desk/projects").json()] == [
        "Core-Wechsel Nord",
        "Gastnetz",
    ]

    loaded = client.get(f"{URL}/{project['id']}").json()
    assert [m["title"] for m in loaded["members"]] == ["Call Betrieb"]
    parent = client.get(f"{URL}/{call['id']}").json()["parent"]
    assert parent == {"id": project["id"], "title": "Core-Wechsel Nord", "shown": True}

    # One level only, and never the note itself.
    assert save(client, other, in_project=project["id"]).status_code == 422
    assert save(client, call, project=True).status_code == 422
    assert save(client, project, in_project=project["id"]).status_code == 422
    assert create_status(client, in_project=call["id"]) == 422

    # A closed project keeps its members but is no longer a new choice.
    closed = save(client, other, status="closed").json()
    assert create_status(client, in_project=closed["id"]) == 422
    assert [p["title"] for p in client.get("/api/m/desk/projects").json()] == ["Core-Wechsel Nord"]
    member = create(client, title="Member")
    member = save(client, member, in_project=project["id"]).json()
    kept = save(client, project, status="closed").json()
    assert save(client, member, body="still member").json()["in_project"] == project["id"]
    assert client.get(f"{URL}/{member['id']}").json()["parent"]["shown"] is False

    # Deleting the project clears the membership and announces the members.
    remove(client, project["id"], revision=kept["revision"])
    reloaded = client.get(f"{URL}/{call['id']}").json()
    assert reloaded["in_project"] is None and reloaded["revision"] == call["revision"] + 1
    announced = {data["id"] for topic, data in events if topic == "desk.changed"}
    assert {call["id"], member["id"]} <= announced


def create_status(client, **fields):
    return client.post(URL, json=fields).status_code


def test_search_finds_network_terms(client):
    create(
        client,
        title="Core-Wechsel Nord",
        type="CHA",
        customer="KNT",
        ticket="CHA-1234",
        body="Uplink auf sw-core-01 an Gi1/0/1, Gateway 192.0.2.10.\nÜbergabe an den Betrieb.",
    )
    create(client, title="Gastnetz", type="SR", customer="Testkunde", body='Kabel "B12" ziehen')
    create(client, title="Andere SR", type="SR", customer="ORX", body="Nichts")
    create(
        client,
        title="Bild",
        body=f"![](images/{'a' * 64}.png) [Link](desk:{'b' * 8}) Ziel",
    )
    for term in ("sw-core-01", "192.0.2.10", "0.2.1", "Gi1/0/1", "CHA-1234", "übergabe", "KNT"):
        assert titles(search(client, term)) == ["Core-Wechsel Nord"], term
    assert titles(search(client, '"B12"')) == ["Gastnetz"]
    assert titles(search(client, "SR Testkunde")) == ["Gastnetz"]
    assert search(client, "SR") == {"items": [], "hint": "Mindestens 3 Zeichen"}
    # Image references and link targets are not indexed.
    assert search(client, "aaaa")["items"] == [] and search(client, "desk:")["items"] == []
    assert titles(search(client, "Ziel")) == ["Bild"]

    hit = search(client, "0.2.1")["items"][0]
    assert any(s["hit"] and s["text"] == "0.2.1" for s in hit["excerpt"])
    assert titles(search(client, "", type="SR")) == ["Andere SR", "Gastnetz"]
    assert titles(search(client, "", customer="knt")) == ["Core-Wechsel Nord"]


def test_customers_and_link_choices(client):
    create(client, title="A", customer="knt")
    create(client, title="Core B", customer="KNT")
    create(client, title="C", customer="ORX")
    assert client.get("/api/m/desk/customers").json() == ["KNT", "ORX"]
    choices = client.get("/api/m/desk/links", params={"q": "co"}).json()
    assert [c["title"] for c in choices] == ["Core B"]
    for n in range(12):
        create(client, title=f"Core {n}")
    choices = client.get("/api/m/desk/links", params={"q": "CORE"}).json()
    assert len(choices) == 10 and choices[0]["title"] == "Core 11"


def test_settings(client, events):
    assert client.get("/api/m/desk/settings").json() == {"types": ["CHA", "SR"], "vim": False}
    saved = client.put(
        "/api/m/desk/settings", json={"types": [" CHA ", "cha", "SR", "", "RFC"], "vim": True}
    ).json()
    assert saved == {"types": ["CHA", "SR", "RFC"], "vim": True}
    assert client.get("/api/m/desk/settings").json() == saved
    assert ("desk.settings", None) in events


def test_images_are_stored_unchanged_and_checked(client, cfg):
    raw = png()
    response = upload(client, raw)
    assert response.status_code == 201
    name = f"{hashlib.sha256(raw).hexdigest()}.png"
    assert response.json() == {"path": f"images/{name}"}
    served = client.get(f"/api/m/desk/images/{name}")
    assert served.content == raw and served.headers["cache-control"] == "no-store"
    assert (cfg.files_dir / "desk" / "images" / name).read_bytes() == raw

    # The real format counts, not the name; JPEG files end in .jpg.
    buf = io.BytesIO()
    Image.new("RGB", (2, 2)).save(buf, "JPEG")
    assert upload(client, buf.getvalue()).json()["path"].endswith(".jpg")
    assert upload(client, b"%PDF-1.7 not an image").status_code == 422
    assert client.post("/api/m/desk/images", json={"image": "**"}).status_code == 422
    assert upload(client, b"\0" * (images.LIMIT + 1)).status_code == 413
    assert client.get("/api/m/desk/images/../netdeck.db").status_code == 404
    assert client.get(f"/api/m/desk/images/{'0' * 64}.png").status_code == 404


def image_row(client, name):
    with client.app.state.core.db.read() as conn:
        return conn.execute("SELECT * FROM desk_images WHERE name=?", (name,)).fetchone()


def test_unreferenced_images_are_removed_after_24_hours(client, cfg):
    core = client.app.state.core
    raw = png("blue")
    path = upload(client, raw).json()["path"]
    name = path.removeprefix("images/")
    pending = image_row(client, name)["unreferenced_since"]
    assert pending

    note = create(client, title="Bild", body=f"Vorher ![](../{path}) nachher")
    assert image_row(client, name)["unreferenced_since"] is None
    later = datetime.now(UTC) + timedelta(days=3)
    assert images.collect(core, later.isoformat()) == 0

    # Removing the reference starts the clock; the file stays for 24 h.
    note = save(client, note, body="ohne Bild").json()
    since = datetime.fromisoformat(image_row(client, name)["unreferenced_since"])
    assert images.collect(core, (since + timedelta(hours=23)).isoformat()) == 0
    # Uploading the same image again restarts the clock.
    upload(client, raw)
    restarted = datetime.fromisoformat(image_row(client, name)["unreferenced_since"])
    assert restarted >= since
    assert images.collect(core, (restarted + timedelta(hours=23)).isoformat()) == 0
    assert images.collect(core, (restarted + timedelta(hours=25)).isoformat()) == 1
    assert image_row(client, name) is None
    assert not (cfg.files_dir / "desk" / "images" / name).exists()

    # Deleting an entry releases its images as well.
    path = upload(client, raw).json()["path"]
    note = create(client, body=f"![]({path})")
    remove(client, note["id"], revision=note["revision"])
    assert image_row(client, name)["unreferenced_since"]

    # Files without a row (an interrupted upload) are cleaned up.
    stray = cfg.files_dir / "desk" / "images" / f"{'c' * 64}.png"
    stray.write_bytes(raw)
    images.collect(core)
    assert not stray.exists()


def test_images_survive_backup_and_restore(client, cfg):
    raw = png("green")
    path = upload(client, raw).json()["path"]
    note = create(client, title="Mit Bild", body=f"![]({path})")
    name = client.post("/api/backups", json={}).json()["name"]
    with zipfile.ZipFile(cfg.backup_dir / name) as zf:
        (member,) = [v for v in zf.infolist() if v.filename.endswith(".png")]
        assert member.compress_type == zipfile.ZIP_STORED
        assert zf.read(member) == raw

    save(client, note, body="leer")
    images.collect(client.app.state.core, (datetime.now(UTC) + timedelta(days=2)).isoformat())
    assert client.get(f"/api/m/desk/images/{path.removeprefix('images/')}").status_code == 404
    assert client.post("/api/backups/restore", json={"name": name}).is_success
    assert client.get(f"/api/m/desk/images/{path.removeprefix('images/')}").content == raw
    assert search(client, "Mit Bild")["items"][0]["id"] == note["id"]


def test_excerpts_of_long_notes(client):
    """The excerpt reads only as much of the body as it needs."""
    filler = "\n".join(f"- [ ] **Zeile** {i} [Link](https://example.com/{i})" for i in range(400))
    create(client, title="Lang", body=f"# Anfang\n{filler}\nPort 10/1/17 am Ende\n{filler}")

    def text(result):
        return "".join(s["text"] for s in result["items"][0]["excerpt"])

    start = text(client.get(URL).json())
    assert start.startswith("Anfang Zeile 0 Link Zeile 1 Link") and start.endswith(" …")
    late = search(client, "10/1/17")
    assert [s["text"] for s in late["items"][0]["excerpt"] if s["hit"]] == ["10/1/17"]
    assert "Port 10/1/17 am Ende Zeile 0 Link" in text(late)
    # A term that only matches the title falls back to the start of the note.
    assert text(search(client, "Lang")) == start

    # Leading markup longer than the SQLite prefix still produces the full excerpt.
    images_prefix = "\n".join(f"![](images/{'a' * 64}.png)" for _ in range(80))
    create(client, title="Markup", body=f"{images_prefix}\nWichtiger Text nach Bildern")
    by_title = {item["title"]: item for item in client.get(URL).json()["items"]}
    assert (
        "".join(s["text"] for s in by_title["Markup"]["excerpt"]) == "Wichtiger Text nach Bildern"
    )


def test_daily_lifecycle(client):
    url = "/api/m/desk/daily/2026-12-17"
    assert client.put(url, json={"body": "  \n"}).json() is None
    assert client.get(url).json() is None
    data = {"body": "- [ ] Uplink"}
    entry = client.put(url, json=data).json()
    assert client.get(url).json() == entry
    assert client.put(url, json=data).status_code == 409
    assert not titles(search(client, ""))
    assert titles(search(client, "Uplink")) == ["Tagesnotiz 17.12.2026"]
    assert titles(search(client, "", kind="daily")) == ["Tagesnotiz 17.12.2026"]
    assert client.get("/api/m/desk/tasks").json()["rows"][0]["entry"] == entry["id"]
    clear = {"id": entry["id"], "revision": 1, "body": ""}
    assert client.put(url, json=clear).json() is None
    assert not titles(search(client, "Uplink"))
    client.put(url, json=data)
    assert client.put(url, json=clear).status_code == 409


def test_dashboard(client, monkeypatch):
    from datetime import date

    from netdeck.modules.desk import dashboard

    monkeypatch.setattr(store, "now", lambda: "2026-12-03T12:00:00+00:00")
    due = create(
        client, kind="task", title="Due", status="waiting", follow_up="2026-12-17", starred=True
    )
    create(client, kind="task", title="Later", status="waiting", follow_up="2026-12-18")
    create(client, kind="task", title="Undated", status="waiting")
    create(client, title="Closed", status="closed", body="- [ ] hidden ⭐")
    create(
        client, title="Project", project=True, body=f"## Test\n- [x] ok\n- [Due](desk:{due['id']})"
    )
    client.put("/api/m/desk/daily/2026-12-03", json={"body": "- [ ] Log ⭐"})
    with client.app.state.core.db.read() as conn:
        data = dashboard.snapshot(conn, date(2026, 12, 17))
        assert dashboard.snapshot(conn, date(2026, 12, 17), True) == data["counts"]
    assert data["counts"] == {"pending": 4, "focus": 2, "due": 1}
    assert data["projects"][0]["phases"] == [{"name": "Test", "done": 1, "total": 2}]
    assert len(data["recent"]) == 5


SKETCH = "0b9f2a1c-1111-4222-8333-444455556666"


def test_notes_name_the_sketches_they_show(client):
    shown = create(client, title="Umbau", body=f"Plan:\n\n![Core \\[A\\]](sketch:{SKETCH})")
    client.put("/api/m/desk/daily/2026-12-18", json={"body": f"- [Core](sketch:{SKETCH})"})
    create(client, title="Andere", body=f"sketch:{SKETCH}")
    found = client.get(f"/api/m/desk/sketches/{SKETCH}/notes").json()
    assert [(n["kind"], n["date"]) for n in found] == [("daily", "2026-12-18"), ("note", None)]
    assert found[1] == {"id": shown["id"], "kind": "note", "title": "Umbau", "date": None}
    # The title of a sketch is part of the text, its address is not.
    assert titles(search(client, "Core", kind="note")) == ["Umbau"]
    assert titles(search(client, "444455556666", kind="note")) == ["Andere"]
    excerpt = search(client, "", kind="note")["items"][1]["excerpt"]
    assert "Core" in excerpt[0]["text"] and "sketch" not in excerpt[0]["text"]
