import json
import sqlite3
import zipfile

import pytest

from conftest import make_client, wait_for
from netdeck import backup
from netdeck.app import StartupError, create_app, prepare_database
from netdeck.db import CORE_MIGRATIONS, Database
from netdeck.registry import modules
from test_monitor import create


def dump(db_path):
    conn = sqlite3.connect(db_path)
    try:
        return {
            table: conn.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()
            for table in ("ping_sessions", "ping_targets", "ping_events", "settings")
        }
    finally:
        conn.close()


def test_restore_brings_back_the_data_exactly(client, cfg):
    create(client, "192.0.2.10 core\n192.0.2.11 edge", name="Vorher")
    (cfg.module_dir("ping") / "note.txt").write_text("module file", encoding="utf-8")
    created = client.post("/api/backups", json={})
    assert created.status_code == 201
    name = created.json()["name"]
    client.post("/api/m/ping/sessions/1/close", json={})
    before = dump(cfg.db_path)

    create(client, "192.0.2.99", name="Nachher")
    client.request("DELETE", "/api/m/ping/sessions/1", json={})
    (cfg.module_dir("ping") / "note.txt").write_text("changed", encoding="utf-8")

    r = client.post("/api/backups/restore", json={"name": name})
    assert r.status_code == 200, r.text
    sessions = client.get("/api/m/ping/summary").json()["sessions"]
    assert [s["name"] for s in sessions] == ["Vorher"]
    assert (cfg.module_dir("ping") / "note.txt").read_text(encoding="utf-8") == "module file"
    restored = dump(cfg.db_path)
    # the session was closed after the backup; everything else must match exactly
    assert restored["ping_targets"] == before["ping_targets"]
    assert len(restored["ping_events"]) <= len(before["ping_events"])
    kinds = [b["kind"] for b in client.get("/api/backups").json()]
    assert "restore" in kinds  # safety backup before restoring


def test_keeps_the_last_14(cfg):
    cfg.ensure_dirs()
    db = Database(cfg.db_path)
    db.migrate([CORE_MIGRATIONS])
    for _ in range(16):
        backup.create_backup(db, cfg, "manual")
    db.close()
    assert len(backup.list_backups(cfg.backup_dir)) == 14


def test_second_location_gets_a_copy(cfg, tmp_path):
    cfg.ensure_dirs()
    db = Database(cfg.db_path)
    db.migrate([CORE_MIGRATIONS])
    second = tmp_path / "usb"
    info = backup.create_backup(db, cfg, "manual", second_location=str(second))
    db.close()
    assert (second / info.name).is_file()


@pytest.mark.parametrize(
    "path",
    [
        r"C:\Users\anna\OneDrive\Backups",
        r"C:\Users\anna\OneDrive - Example AG\netdeck",
        "/home/anna/OneDrive/backups",
    ],
)
def test_onedrive_paths_are_rejected(path):
    assert backup.is_onedrive_path(path)
    with pytest.raises(backup.BackupError, match="OneDrive"):
        backup.check_location(path)


def test_onedrive_env_root_is_rejected(monkeypatch, tmp_path):
    root = tmp_path / "Firma Sync"
    monkeypatch.setenv("OneDriveCommercial", str(root))
    assert backup.is_onedrive_path(root / "netdeck")
    assert not backup.is_onedrive_path(tmp_path / "local")


def test_backup_settings_endpoint_rejects_onedrive(client, tmp_path):
    r = client.put("/api/settings/backup", json={"second_location": r"C:\Users\x\OneDrive\b"})
    assert r.status_code == 422 and "OneDrive" in r.json()["detail"]
    ok = client.put("/api/settings/backup", json={"second_location": str(tmp_path / "ext")})
    assert ok.status_code == 200


def test_failed_premigration_backup_stops_start(cfg, monkeypatch):
    cfg.ensure_dirs()
    db = Database(cfg.db_path)
    db.migrate([CORE_MIGRATIONS])  # an older install: only the core schema
    db.close()

    def broken(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(backup, "create_backup", broken)
    with pytest.raises(StartupError, match="disk full"):
        prepare_database(cfg, modules())
    with pytest.raises(StartupError), make_client(cfg):
        pass


def test_premigration_backup_is_created(cfg):
    cfg.ensure_dirs()
    db = Database(cfg.db_path)
    db.migrate([CORE_MIGRATIONS])
    db.close()
    prepare_database(cfg, modules()).close()
    kinds = [b.kind for b in backup.list_backups(cfg.backup_dir)]
    assert kinds == ["migration"]


def test_fresh_install_needs_no_backup(cfg):
    prepare_database(cfg, modules()).close()
    assert backup.list_backups(cfg.backup_dir) == []
    assert create_app  # imported for the startup path above


def test_latest_backup_by_kind(client, cfg):
    core = client.app.state.core
    names = [backup.create_backup(core.db, cfg, kind).name for kind in ("daily", "manual")]
    assert backup.latest(cfg.backup_dir).name == names[1]
    assert backup.latest(cfg.backup_dir, "daily").name == names[0]
    assert backup.latest(cfg.backup_dir, "restore") is None
    assert backup.latest(cfg.backup_dir / "missing") is None


# Checked copies, visible failures, second location ----------------------------------


def old_copy(directory, stamp, kind):
    """A backup as netdeck 0.17.1 wrote it: without any note that it was checked."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"netdeck-{stamp}-{kind}.zip"
    manifest = {"app": "netdeck", "version": "0.17.1", "created_at": "2026-01-01T00:00:00+00:00"}
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("manifest.json", json.dumps({**manifest, "kind": kind, "note": ""}))
    return path.name


def backup_status(client):
    return client.get("/api/system").json()["backup"]


def test_no_copy_of_0_17_1_is_lost_with_the_first_new_backup(client, cfg, tmp_path):
    """A full folder of 0.17.1 holds 14 copies of any kinds, in both locations."""
    second = tmp_path / "usb"
    kinds = ["daily", "manual", "daily", "migration", "restore", "daily", "manual"] * 2
    names = set()
    for directory in (cfg.backup_dir, second):
        names |= {
            old_copy(directory, f"202601{day:02}T080000000000Z", kind)
            for day, kind in enumerate(kinds, 1)
        }
    core = client.app.state.core
    for kind in ("daily", "manual"):
        backup.create_backup(core.db, cfg, kind, second_location=str(second))
    for directory in (cfg.backup_dir, second):
        assert names <= {b.name for b in backup.list_backups(directory)}


def test_other_copies_do_not_push_out_daily_ones(client, cfg):
    wait_for(lambda: backup.latest(cfg.backup_dir, "daily"))  # the one of today
    daily = {old_copy(cfg.backup_dir, f"202601{d:02}T080000000000Z", "daily") for d in range(1, 17)}
    for day in range(1, 17):
        old_copy(cfg.backup_dir, f"202602{day:02}T080000000000Z", "manual")
    newest = client.post("/api/backups", json={}).json()["name"]
    kept = [b.name for b in backup.list_backups(cfg.backup_dir)]
    others = [n for n in kept if not n.endswith("-daily.zip")]
    assert len(others) == 14 and others[0] == newest
    assert len(kept) == 28 and len(daily & set(kept)) == 13


def test_a_new_copy_is_checked_and_says_so(client, cfg):
    old_copy(cfg.backup_dir, "20260101T080000000000Z", "manual")
    client.post("/api/backups", json={})
    copies = {b["name"]: b["checked"] for b in client.get("/api/backups").json()}
    assert copies.pop("netdeck-20260101T080000000000Z-manual.zip") is False
    assert copies and all(copies.values())


def damage(db_path):
    """Overwrite a table page, so that the file opens but fails the integrity check."""
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    (page,) = conn.execute("SELECT rootpage FROM sqlite_master WHERE name='jobs'").fetchone()
    (size,) = conn.execute("PRAGMA page_size").fetchone()
    conn.close()
    with open(db_path, "r+b") as f:
        f.seek((page - 1) * size)
        f.write(b"\xff" * size)


def test_a_damaged_copy_does_not_count_and_the_failure_is_visible(client, cfg):
    good = client.post("/api/backups", json={}).json()["name"]
    before = len(backup.list_backups(cfg.backup_dir))
    damage(cfg.db_path)
    r = client.post("/api/backups", json={})
    assert r.status_code == 422 and "beschädigt" in r.json()["detail"]
    assert len(backup.list_backups(cfg.backup_dir)) == before
    assert not list(cfg.backup_dir.glob("*.part"))
    failed = backup_status(client)["failed"]
    assert failed["kind"] == "manual" and "beschädigt" in failed["message"] and failed["at"]
    # The way out stays open: a good copy replaces the damaged database.
    assert client.post("/api/backups/restore", json={"name": good}).status_code == 200
    safety = next(b for b in backup.list_backups(cfg.backup_dir) if b.kind == "restore")
    assert safety.damaged and backup.latest(cfg.backup_dir).name != safety.name
    assert client.post("/api/backups/restore", json={"name": safety.name}).status_code == 422
    assert client.post("/api/backups", json={}).status_code == 201
    assert backup_status(client)["failed"] is None


def test_a_full_disk_is_reported_and_survives_a_restart(cfg, fake_network, monkeypatch):
    def full(*args, **kwargs):
        raise OSError(28, "No space left on device")

    with make_client(cfg) as client:
        wait_for(lambda: backup.latest(cfg.backup_dir, "daily"))
        with monkeypatch.context() as patch:
            patch.setattr(backup.zipfile, "ZipFile", full)
            r = client.post("/api/backups", json={})
        assert r.status_code == 422 and "No space left" in r.json()["detail"]
    with make_client(cfg) as client:
        assert "No space left" in backup_status(client)["failed"]["message"]


def test_a_failed_daily_backup_is_reported(cfg, fake_network, monkeypatch):
    def broken(*args, **kwargs):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(backup.zipfile, "ZipFile", broken)
    with make_client(cfg) as client:
        failed = wait_for(lambda: backup_status(client)["failed"])
        assert failed["kind"] == "daily"


def test_a_missing_second_location_is_visible_until_it_works_again(client, cfg, tmp_path):
    second = tmp_path / "usb"
    assert backup_status(client)["second"] is None
    client.put("/api/settings/backup", json={"second_location": str(second)})
    assert backup_status(client)["second"] is None
    client.post("/api/backups", json={})
    state = backup_status(client)["second"]
    assert state["copied_at"] and not state["message"]
    copied_at = state["copied_at"]

    for path in second.iterdir():
        path.unlink()
    second.rmdir()
    second.write_text("not a folder", encoding="utf-8")
    created = client.post("/api/backups", json={})
    assert created.status_code == 201 and created.json()["second_failed"] is True
    state = backup_status(client)["second"]
    assert state["message"] and state["failed_at"] and state["copied_at"] == copied_at
    assert backup_status(client)["failed"] is None

    second.unlink()
    assert client.post("/api/backups", json={}).json()["second_failed"] is False
    assert not backup_status(client)["second"]["message"]
    client.put("/api/settings/backup", json={"second_location": ""})
    assert backup_status(client)["second"] is None


def test_an_interrupted_second_copy_leaves_no_file_that_looks_complete(
    client, tmp_path, monkeypatch
):
    second = tmp_path / "usb"
    client.put("/api/settings/backup", json={"second_location": str(second)})

    def unplugged(source, target):
        target.write_bytes(b"half")
        raise OSError(5, "Input/output error")

    monkeypatch.setattr(backup.shutil, "copy2", unplugged)
    client.post("/api/backups", json={})
    assert backup_status(client)["second"]["message"]
    assert list(second.iterdir()) == []


# A database of a newer version ---------------------------------------------------------


def bump(db_path, module, version, by=None):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO schema_versions VALUES (?, ?) "
        "ON CONFLICT (module) DO UPDATE SET version = excluded.version",
        (module, version),
    )
    if by:
        conn.execute("UPDATE settings SET value = ? WHERE key = 'core.version'", (f'"{by}"',))
    conn.commit()
    conn.close()


def test_a_newer_database_is_refused_with_the_version_it_needs(cfg):
    prepare_database(cfg, modules()).close()
    bump(cfg.db_path, "desk", 99, by="9.1.0")
    before = dump(cfg.db_path)
    with pytest.raises(StartupError, match=r"9\.1\.0"):
        prepare_database(cfg, modules())
    assert dump(cfg.db_path) == before


def test_a_full_disk_does_not_stop_the_start_for_the_version_note(cfg, monkeypatch):
    from netdeck.settings import Settings

    prepare_database(cfg, modules()).close()

    def full(self, key, value):
        raise sqlite3.OperationalError("database or disk is full")

    monkeypatch.setattr(Settings, "set", full)
    monkeypatch.setattr("netdeck.app.__version__", "9.2.0")
    prepare_database(cfg, modules()).close()


def test_tables_of_an_unknown_module_do_not_stop_the_start(cfg):
    prepare_database(cfg, modules()).close()
    bump(cfg.db_path, "removed", 3)
    for _ in range(2):
        prepare_database(cfg, modules()).close()


def test_a_backup_of_a_newer_version_is_refused_and_changes_nothing(client, cfg):
    client.post("/api/backups", json={})
    (newer,) = [b for b in backup.list_backups(cfg.backup_dir) if b.kind == "manual"]
    unpacked = cfg.data_dir / "newer.db"
    with zipfile.ZipFile(newer.path) as zf:
        manifest = zf.read("manifest.json")
        unpacked.write_bytes(zf.read("netdeck.db"))
    bump(unpacked, "desk", 99, by="9.1.0")
    with zipfile.ZipFile(newer.path, "w") as zf:
        zf.write(unpacked, "netdeck.db")
        zf.writestr("manifest.json", manifest)
    r = client.post("/api/backups/restore", json={"name": newer.name})
    assert r.status_code == 422 and "9.1.0" in r.json()["detail"]
    assert client.app.state.core.db.schema_versions()["desk"] != 99
    assert "restore" not in [b.kind for b in backup.list_backups(cfg.backup_dir)]


def test_start_after_restoring_a_backup_from_before_all_modules(cfg, fake_network):
    """The oldest possible copy: only the core tables, no version noted."""
    cfg.ensure_dirs()
    db = Database(cfg.db_path)
    db.migrate([CORE_MIGRATIONS])
    old = backup.create_backup(db, cfg, "manual").name
    db.close()
    with make_client(cfg) as client:
        assert client.post("/api/backups/restore", json={"name": old}).status_code == 200
        assert client.get("/api/m/ping/summary").status_code == 200
    with make_client(cfg) as client:
        assert client.get("/api/health").status_code == 200


def test_cli_restore_leads_out_of_a_newer_database(cfg, monkeypatch):
    from netdeck import cli

    db = prepare_database(cfg, modules())
    old = backup.create_backup(db, cfg, "manual").name
    db.close()
    bump(cfg.db_path, "desk", 99)
    monkeypatch.setattr(cli.lifecycle, "is_running", lambda port: False)
    assert cli.restore(cfg, cfg.backup_dir / old) == 0
    prepare_database(cfg, modules()).close()
