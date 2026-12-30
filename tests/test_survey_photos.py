"""Local photo processing, immutable publication and rollback."""

import base64
import io
import threading
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from PIL import Image

from netdeck import backup
from netdeck.app import migration_sets
from netdeck.modules.survey import photos
from netdeck.registry import modules
from test_assessment import RACK, A, B, create, save

SETS = migration_sets(modules())


def picture():
    image = Image.new("RGB", (3000, 1200), "blue")
    exif = Image.Exif()
    exif[274] = 6
    exif[34853] = {1: "N", 2: (47, 2, 3)}
    buf = io.BytesIO()
    image.save(buf, "JPEG", exif=exif)
    return base64.b64encode(buf.getvalue()).decode()


def upload(client, url, revision, key=A, target="project", image=None):
    return client.post(
        url + "/photos",
        json=dict(revision=revision, generation=0, id=key, target=target, image=image or picture()),
    )


def test_photo_normalization_approval_and_restore(client, cfg):
    url = create(client)
    save(client, url, 1, sites={A: "Site"}, objects={RACK: dict(site=A, kind="rack", name="R")})
    target = "object:" + RACK
    response = upload(client, url, 2, target=target)
    assert response.status_code == 201, response.text
    photo = response.json()["photo"]
    assert not photo["approved"] and photo["rotation"] == 0
    image_url = url + "/photos/" + A
    assert client.get(image_url).headers["cache-control"] == "no-store"
    raw = client.get(image_url).content
    with Image.open(io.BytesIO(raw)) as im:
        assert im.size == (1024, 2560) and not im.getexif()
    assert upload(client, url, 3, B, "question:project:general.brief.goal").status_code == 201
    assert len(list(cfg.module_dir("survey").glob("*.jpg"))) == 1
    photo.update(caption="Rack", rotation=90, approved=True)
    save(client, url, 4, photos={A: photo})
    assert client.get(image_url).content == raw
    name = client.post("/api/backups", json={}).json()["name"]
    with zipfile.ZipFile(cfg.backup_dir / name) as zf:
        (jpg,) = [v for v in zf.infolist() if v.filename.endswith(".jpg")]
        assert jpg.compress_type == zipfile.ZIP_STORED
    save(client, url, 5, photos={A: None})
    assert client.get(url + "/photos/" + B).content == raw
    save(client, url, 6, photos={B: None})
    assert not list(cfg.module_dir("survey").glob("*.jpg"))
    assert client.post("/api/backups/restore", json={"name": name}).is_success
    assert client.get(image_url + "?generation=0").status_code == 409
    assert client.get(image_url + "?generation=1").content == raw
    restored = client.get(url).json()["data"]["photos"]
    assert client.request("DELETE", url + "?revision=5&generation=0", json={}).status_code == 409
    assert client.patch(url, json={"revision": 5, "objects": {RACK: None}}).status_code == 422
    assert restored[A] == photo and not restored[B]["approved"]
    assert client.get(image_url).content == raw
    assert (
        client.patch(
            url, json={"revision": 5, "generation": 0, "fields": {"notes": "stale"}}
        ).status_code
        == 409
    )


def test_invalid_images_and_links(client, cfg):
    path = create(client)
    assert upload(client, path, 1, image="broken").status_code == 422
    assert upload(client, path, 1, target="object:" + A).status_code == 422
    assert client.post(path + "/photos", files={"file": ("photo", b"raw")}).status_code == 403
    assert not client.get(path).json()["data"]["photos"]
    assert not list(cfg.files_dir.rglob("*.jpg"))


def test_concurrent_import_backup_and_restore(client, cfg, monkeypatch):
    url = create(client)
    name = client.post("/api/backups", json={}).json()["name"]
    entered, release = threading.Event(), threading.Event()
    original = photos.optimize

    def pause(encoded):
        result = original(encoded)
        entered.set()
        assert release.wait(8)
        return result

    monkeypatch.setattr(photos, "optimize", pause)
    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(upload, client, url, 1)
        try:
            assert entered.wait(5)
            assert client.post("/api/backups/restore", json={"name": name}).is_success
        finally:
            release.set()
        assert future.result().status_code == 409
    assert not list(cfg.files_dir.rglob("*.jpg"))
    for file in cfg.backup_dir.glob("*.zip"):
        with zipfile.ZipFile(file) as archive:
            assert not any(n.endswith(".jpg") for n in archive.namelist())


def test_failed_file_swap_rolls_back_both_stores(client, cfg, monkeypatch):
    url = create(client)
    name = client.post("/api/backups", json={}).json()["name"]
    assert upload(client, url, 1).is_success
    orig = Path.rename

    def fail(self, dest):
        if self.name == "files" and dest == cfg.files_dir:
            raise OSError("busy")
        return orig(self, dest)

    monkeypatch.setattr(Path, "rename", fail)
    with pytest.raises(backup.BackupError):
        backup.restore_backup(client.app.state.core.db, cfg, cfg.backup_dir / name, SETS)
    assert client.get(url).json()["revision"] == 2
    assert client.get(url + "/photos/" + A).is_success
    assert not (cfg.data_dir / ".restore-pending").exists()


def test_backup_pins_image_without_holding_writer(client, cfg, monkeypatch):
    url = create(client)
    assert upload(client, url, 1).is_success
    # Block the image copy after the database snapshot.
    entered, release = threading.Event(), threading.Event()
    original = zipfile.ZipFile.write

    def pause(self, filename, *args, **kwargs):
        if str(filename).endswith(".jpg"):
            entered.set()
            assert release.wait(10)
        return original(self, filename, *args, **kwargs)

    monkeypatch.setattr(zipfile.ZipFile, "write", pause)
    db = client.app.state.core.db
    with ThreadPoolExecutor(2) as pool:
        pending = pool.submit(backup.create_backup, db, cfg, "manual")
        try:
            assert entered.wait(5)
            pool.submit(save, client, url, 2, photos={A: None}).result(timeout=5)
            assert not list(cfg.files_dir.rglob("*.jpg"))
        finally:
            release.set()
        name = pending.result().name
    assert client.post("/api/backups/restore", json={"name": name}).is_success
    assert client.get(url + "/photos/" + A).is_success


def test_interrupted_restore_recovers_before_startup(client, cfg, monkeypatch):
    url = create(client)
    archive = client.post("/api/backups", json={}).json()["name"]
    assert upload(client, url, 1).is_success
    db = client.app.state.core.db
    previous = backup._copy_database

    def interrupt(source, writer):
        previous(source, writer)
        raise InterruptedError

    # Model termination after publishing the new DB, before committing the swap.
    with monkeypatch.context() as patch:
        patch.setattr(backup, "_copy_database", interrupt)
        patch.setattr(backup, "recover_restore", lambda *args: None)
        with pytest.raises(backup.BackupError):
            backup.restore_backup(db, cfg, cfg.backup_dir / archive, SETS)
    assert (cfg.data_dir / ".restore-pending").is_dir()
    backup.recover_restore(db, cfg)
    assert client.get(url).json()["revision"] == 2
    assert client.get(url + "/photos/" + A).is_success


def test_missing_version_photo_rejected_in_both_directions(client, cfg):
    import json

    url = create(client)
    assert upload(client, url, 1).is_success
    assert client.post(
        url + "/complete", json=dict(revision=2, generation=0, acknowledge=True)
    ).is_success
    assert client.post(url + "/reopen", json=dict(revision=3, generation=0)).is_success
    save(client, url, 4, photos={A: None})
    (path,) = cfg.module_dir("survey").glob("*.jpg")
    path.rename(hidden := cfg.data_dir / "hidden.jpg")
    try:
        assert client.post("/api/backups", json={}).status_code == 422
    finally:
        hidden.rename(path)
    name = client.post("/api/backups", json={}).json()["name"]
    partial = cfg.backup_dir / "incomplete.zip"
    with zipfile.ZipFile(cfg.backup_dir / name) as src, zipfile.ZipFile(partial, "w") as dest:
        dest.writestr("netdeck.db", src.read("netdeck.db"))
        dest.writestr(
            "manifest.json", json.dumps(dict(json.loads(src.read("manifest.json")), files=[]))
        )
    with pytest.raises(backup.BackupError):
        backup.restore_backup(client.app.state.core.db, cfg, partial, SETS)
    archived = client.get(url + "/photos/" + A + "?version=1&generation=0")
    assert archived.is_success
    assert archived.headers["cache-control"] == "private, max-age=31536000, immutable"


def test_restore_generation_survives_restart(cfg):
    from conftest import make_client

    with make_client(cfg) as client:
        url = create(client)
        name = client.post("/api/backups", json={}).json()["name"]
        assert client.post("/api/backups/restore", json={"name": name}).is_success
        generation = client.get(url + "?edit=true").json()["generation"]
    with make_client(cfg) as client:
        patch = dict(revision=1, generation=0, fields={"notes": "Old"})
        assert client.patch(url, json=patch).status_code == 409
        assert client.patch(url, json=dict(patch, generation=generation)).is_success


def test_good_restore_can_repair_the_same_missing_photo(client, cfg):
    url = create(client)
    assert upload(client, url, 1).is_success
    name = client.post("/api/backups", json={}).json()["name"]
    (path,) = cfg.module_dir("survey").glob("*.jpg")
    path.rename(cfg.data_dir / "missing.jpg")
    assert client.post("/api/backups/restore", json={"name": name}).is_success
    assert client.get(url + "/photos/" + A).is_success
    safety = next(b for b in backup.list_backups(cfg.backup_dir) if b.kind == "restore")
    with zipfile.ZipFile(safety.path) as zf:
        assert zf.read("files/survey/" + path.name) == path.read_bytes()


def test_restore_older_archive_preserves_damaged_live_state(client, cfg):
    import json

    url = create(client)
    name = client.post("/api/backups", json={}).json()["name"]
    assert upload(client, url, 1).is_success
    (path,) = cfg.module_dir("survey").glob("*.jpg")
    path.rename(cfg.data_dir / "missing.jpg")
    assert client.post("/api/backups/restore", json={"name": name}).is_success
    assert not client.get(url).json()["data"]["photos"]
    safety = next(b for b in backup.list_backups(cfg.backup_dir) if b.kind == "restore")
    assert safety.incomplete
    assert backup.latest(cfg.backup_dir).name != safety.name
    with zipfile.ZipFile(safety.path) as zf:
        assert json.loads(zf.read("manifest.json"))["missing_files"] == [
            "files/survey/" + path.name
        ]
    assert client.post("/api/backups/restore", json={"name": safety.name}).status_code == 422


def test_cli_restores_before_migrating_a_damaged_live_database(cfg, monkeypatch):
    from conftest import make_client
    from netdeck import cli
    from netdeck.db import Database

    with make_client(cfg) as client:
        url = create(client)
        name = client.post("/api/backups", json={}).json()["name"]
        assert upload(client, url, 1).is_success
    (path,) = cfg.module_dir("survey").glob("*.jpg")
    path.rename(cfg.data_dir / "missing.jpg")
    db = Database(cfg.db_path)
    try:
        with db.write() as conn:
            conn.execute("UPDATE schema_versions SET version=4 WHERE module='survey'")
    finally:
        db.close()
    monkeypatch.setattr(cli.lifecycle, "is_running", lambda port: False)
    assert cli.restore(cfg, cfg.backup_dir / name) == 0
    with make_client(cfg) as client:
        assert not client.get(url).json()["data"]["photos"]


def test_remove_photo_and_target_together(client):
    url = create(client)
    save(client, url, 1, sites={A: "Site"}, objects={RACK: dict(site=A, kind="rack", name="R")})
    assert upload(client, url, 2, target="object:" + RACK).is_success
    assert client.patch(url, json=dict(revision=3, objects={RACK: None})).status_code == 422
    save(client, url, 3, objects={RACK: None}, photos={A: None})
    data = client.get(url).json()["data"]
    assert not data["photos"] and not data["objects"]


def test_photo_read_allows_writes_and_checks_generation(client, monkeypatch):
    url = create(client)
    assert upload(client, url, 1).is_success
    image = url + "/photos/" + A + "?generation=0"
    db = client.app.state.core.db
    original = Path.read_bytes
    entered, release = threading.Event(), threading.Event()

    def paused(path):
        if path.suffix == ".jpg":
            entered.set()
            assert release.wait(5)
        return original(path)

    def write():
        with db.exclusive():
            db.advance_generation()

    monkeypatch.setattr(Path, "read_bytes", paused)
    with ThreadPoolExecutor(2) as executor:
        reader = executor.submit(client.get, image)
        try:
            assert entered.wait(5)
            executor.submit(write).result(timeout=2)
        finally:
            release.set()
        assert reader.result().status_code == 409
    fresh = client.get(url + "/photos/" + A + "?generation=1")
    assert fresh.headers["cache-control"] == "private, max-age=3600"
    assert client.get(image).status_code == 409
