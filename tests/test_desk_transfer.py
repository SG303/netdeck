"""Desk ZIP exchange through the same endpoints as the browser."""

import base64
import io
import zipfile

import pytest

from netdeck.modules.desk import images, transfer
from test_desk import create, png, remove, upload

API = "/api/m/desk"


def archive(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def preview(client, data):
    return client.post(API + "/import", json={"archive": base64.b64encode(data).decode()})


def confirm(client, plan):
    return client.post(API + "/import/" + plan["id"], json={"client": "test"})


def test_roundtrip(client):
    path = upload(client, png()).json()["path"]
    project = create(client, title="Büro Süd", project=True, body="## A\n- [x] Test")
    note = create(
        client,
        title="Call",
        in_project=project["id"],
        body=f"[[Büro Süd]]\n![]({path})\n![](../{path})\n\n",
    )
    task = create(
        client, kind="task", title="Check", starred=True, status="waiting", follow_up="2027-02-03"
    )
    day = client.put(
        API + "/daily/2026-12-18", json={"body": f"- [Check](desk:{task['id']})"}
    ).json()
    plan = client.post(API + "/export", json={}).json()
    assert not plan["warnings"]
    data = client.get(API + "/export/" + plan["id"]).content
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert z.read(path) == png()
        assert b"../images/" in z.read(f"notes/call-{note['id'][:8]}.md")
        assert f"notes/buero-sued-{project['id'][:8]}.md" in z.namelist()
    for e in (note, project, task, day):
        assert remove(client, e["id"], revision=1).is_success
    core = client.app.state.core
    assert images.collect(core, "2099-01-01T00:00:00+00:00") == 1
    assert not core.db.query("SELECT * FROM desk_images")
    check = preview(client, data).json()
    assert check["new"] == 4 and not check["warnings"]
    assert confirm(client, check).json()["imported"] == 4
    assert client.get(API + "/" + path).content == png()
    assert client.get(API + "/tasks").json()["progress"][project["id"]]["done"] == 1
    for e in (note, project, task, day):
        current = client.get(API + "/entries/" + e["id"]).json()
        assert {k: current[k] for k in e} == e
    again = preview(client, data).json()
    assert again["identical"] == 4 and again["new"] == 0 and not again["warnings"]


def test_converted_links_images_and_warnings(client, cfg):
    target = create(client, title="Ziel")
    create(client, title="Doppelt")
    create(client, title="Doppelt")
    code = "`[[Ziel]]`\n~~~\n![[Foto.png]] [[Ziel]]\n~~~\n    [[Ziel]]"
    text = f"""---
unknown: word
in_project: 12345678-1234-1234-1234-111111111111
---
[[Ziel]] [[Ziel|Text]] [[Ziel#Test]]
[[Doppelt]] [[Fehlt]] ![[Fehlt.jpg]]
![[Foto.png]] ![Alt](Foto.png)
{code}"""
    plan = preview(client, archive({"Notiz.md": text, "Foto.png": png()})).json()
    assert not plan["native"] and plan["new"] == plan["images"] == 1
    for issue in ("unknown", "Projekt", "Doppelt", "Fehlt.jpg", "Linkziel", "Duplikate"):
        assert issue in str(plan["warnings"])
    assert not (cfg.files_dir / "desk" / "images").exists()
    assert confirm(client, plan).json() == {"imported": 1}
    assert confirm(client, plan).status_code == 410
    row = client.app.state.core.db.query_one("SELECT * FROM desk_entries WHERE title='Notiz'")
    assert row["body"].count(f"desk:{target['id']}") == 3
    assert row["body"].endswith(code)
    assert "[[Doppelt]] [[Fehlt]] ![[Fehlt.jpg]]" in row["body"]
    assert row["in_project"] is None
    name = next((cfg.files_dir / "desk" / "images").iterdir())
    assert name.read_bytes() == png()
    assert row["body"].count(f"images/{name.name}") == 2


def test_cancel_and_expiry(client, monkeypatch):
    data = archive({"a.md": "OK"})
    plan = preview(client, data).json()
    assert client.request("DELETE", API + "/transfer/" + plan["id"], json={}).is_success
    assert confirm(client, plan).status_code == 410
    monkeypatch.setattr(transfer, "TTL", 0)
    plan = preview(client, data).json()
    assert confirm(client, plan).status_code == 410
    assert not client.get(API + "/entries").json()["items"]


def test_conflicts_and_late_conflict_roll_back_files(client, cfg):
    key = "12345678-1234-1234-1234-111111111111"
    data = archive({"a.md": "![[x.png]]", "b.md": f"---\nid: {key}\n---\nB", "x.png": png()})
    plan = preview(client, data).json()
    other = preview(client, archive({"b.md": f"---\nid: {key}\n---\nEdited"})).json()
    assert confirm(client, other).is_success
    assert confirm(client, plan).status_code == 409
    assert not list((cfg.files_dir / "desk" / "images").iterdir())
    assert not client.app.state.core.db.query("SELECT * FROM desk_images")
    assert len(client.get(API + "/entries").json()["items"]) == 1
    check = preview(client, data).json()
    assert check["new"] == 1 and len(check["conflicts"]) == 1
    assert confirm(client, check).json() == {"imported": 1}
    assert client.get(API + "/entries/" + key).json()["body"] == "Edited"


@pytest.mark.parametrize(
    "name",
    ["../x.md", "/x.md", "C:/x.md", "notes/../../x.md", "a\\b.md", "fake.png", "desk-format.txt"],
)
def test_rejects_invalid_archives(client, name):
    # zipfile turns backslashes into slashes when writing on Windows, so patch the raw name.
    safe = "x" * len(name)
    data = archive({safe: "invalid"}).replace(safe.encode(), name.encode())
    assert preview(client, data).status_code == 422


def test_limits_and_symlinks(client, monkeypatch):
    link = zipfile.ZipInfo("link.md")
    link.external_attr = 0o120777 << 16
    assert preview(client, archive({link: "a.md"})).status_code == 422
    assert preview(client, b"not a zip").status_code == 422
    assert preview(client, archive({"a.md": "x" * 1_000_001})).status_code == 413
    monkeypatch.setattr(transfer, "MAX_FILES", 1)
    assert preview(client, archive({"a.md": "1", "b.md": "2"})).status_code == 413
    monkeypatch.setattr(transfer, "MAX_TOTAL", 3)
    assert preview(client, archive({"a.md": "1234"})).status_code == 413
    monkeypatch.setattr(transfer, "MAX_ZIP", 1)
    assert preview(client, archive({})).status_code == 413
    assert client.post(API + "/export", json={}).json()["warnings"]


def test_invalid_fields_and_duplicate_days_block_confirmation(client):
    daily = "---\nkind: daily\ndate: 2026-01-01\n---\nExample"
    plan = preview(
        client,
        archive(
            {
                "a.md": daily,
                "b.md": daily,
                "c.md": "---\nkind: task\nstatus: active\n---\nTest",
                "d.md": "---\nproject: yes\n---\n",
            }
        ),
    ).json()
    assert len(plan["errors"]) == 3 and "id" not in plan


def test_sketches_stay_links_and_the_export_says_so(client):
    sketch = "0b9f2a1c-1111-4222-8333-444455556666"
    body = f"![Plan](sketch:{sketch})\n\n[nochmals](sketch:{sketch})"
    note = create(client, title="Umbau", body=body)
    plan = client.post(API + "/export", json={}).json()
    assert plan["sketches"] == 1 and not plan["warnings"]
    data = client.get(API + "/export/" + plan["id"]).content
    remove(client, note["id"], revision=1)
    assert confirm(client, preview(client, data).json()).json() == {"imported": 1}
    assert client.get(f"{API}/entries/{note['id']}").json()["body"] == body
    # A converted archive keeps the link too, without calling it a missing image.
    check = preview(client, archive({"a.md": f"![Plan](sketch:{sketch})"})).json()
    assert not [w for w in check["warnings"] if "Bild" in w]
