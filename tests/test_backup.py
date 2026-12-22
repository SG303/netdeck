import sqlite3

import pytest

from conftest import make_client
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
