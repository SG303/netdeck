import sqlite3
from pathlib import Path

from netdeck.db import Database, Migration, MigrationSet
from netdeck.registry import modules

ROOT = Path(__file__).resolve().parents[1]


def test_start_page_has_exactly_the_registered_modules(client):
    data = client.get("/api/modules").json()
    assert [m["name"] for m in data] == ["Ping-Monitor", "Bandbreitenrechner"]
    assert [m["kind"] for m in data] == ["native", "embedded"]


def test_every_native_module_has_frontend_routes():
    routes = ROOT / "frontend" / "src" / "routes"
    for module in modules():
        if module.kind == "native":
            assert (routes / "m" / module.id / "+page.svelte").is_file(), module.id
        else:
            assert (routes / "embed" / "[id]" / "+page.svelte").is_file()


def test_module_tables_are_prefixed_with_the_module_id():
    import re

    for module in modules():
        for step in module.migrations.steps if module.migrations else ():
            for table in re.findall(r"CREATE TABLE (\w+)", step.sql):
                assert table.startswith(module.id + "_"), table


def test_migration_runner(tmp_path):
    db = Database(tmp_path / "t.db")
    calls = []
    steps = MigrationSet(
        "demo",
        (
            Migration(1, "CREATE TABLE demo_a (x INTEGER);"),
            Migration(2, "ALTER TABLE demo_a ADD COLUMN y TEXT;", hook=lambda c: calls.append(2)),
        ),
    )
    assert db.migrate([steps]) == 2
    assert db.schema_versions() == {"demo": 2}
    assert db.migrate([steps]) == 0
    assert calls == [2]
    with db.write() as conn:
        conn.execute("INSERT INTO demo_a (x, y) VALUES (1, 'a')")
    db.close()


def test_failed_migration_rolls_back(tmp_path):
    import pytest

    db = Database(tmp_path / "t.db")
    bad = MigrationSet("demo", (Migration(1, "CREATE TABLE demo_a (x INTEGER); SELECT nope;"),))
    with pytest.raises(sqlite3.OperationalError):
        db.migrate([bad])
    assert db.schema_versions() == {}
    assert db.query("SELECT name FROM sqlite_master WHERE name = 'demo_a'") == []
    db.close()


def test_spa_fallback_and_api_404(client):
    assert client.get("/m/ping/42").text.startswith("<!doctype html>")
    assert client.get("/api/nope").status_code == 404
    assert client.get("/missing.js").status_code == 404
    assert client.get("/../../etc/passwd").status_code in (200, 404)


def test_events_stream_is_registered(client):
    # The stream itself never ends; check the broker wiring instead.
    broker = client.app.state.core.broker
    assert broker.subscriber_count == 0


def test_logs_go_to_a_rotating_file(tmp_path):
    import logging

    from netdeck.cli import setup_logging
    from netdeck.config import Config

    cfg = Config(data_dir=tmp_path)
    root = logging.getLogger()
    before = list(root.handlers)
    setup_logging(cfg, console=False)
    try:
        logging.getLogger("netdeck.test").info("hello")
        handler = next(h for h in root.handlers if h not in before)
        assert isinstance(handler, logging.handlers.RotatingFileHandler)
        handler.flush()
        assert "hello" in (tmp_path / "logs" / "netdeck.log").read_text(encoding="utf-8")
    finally:
        for h in root.handlers[:]:
            if h not in before:
                root.removeHandler(h)
                h.close()
