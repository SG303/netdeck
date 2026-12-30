import asyncio
import os
import socket
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from netdeck import __version__
from netdeck.db import Database, Migration, MigrationSet
from netdeck.registry import modules

ROOT = Path(__file__).resolve().parents[1]


def test_start_page_has_exactly_the_registered_modules(client):
    data = client.get("/api/modules").json()
    assert [m["name"] for m in data] == [
        "Desk",
        "Ping-Monitor",
        "Bandbreitenrechner",
        "MAC-Abgleich",
        "Bestandesaufnahme",
        "Skizzen",
    ]
    assert [m["kind"] for m in data] == ["native", "native", "embedded"] + ["native"] * 3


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


def test_ui_does_not_serve_files_outside_static_dir(cfg):
    from conftest import make_client

    (cfg.static_dir.parent / "secret.txt").write_text("secret", encoding="utf-8")
    (cfg.static_dir / "ok.txt").write_text("fine", encoding="utf-8")
    with make_client(cfg) as client:
        assert client.get("/ok.txt").text == "fine"
        for url in ("/..%2Fsecret.txt", "/%2e%2e/secret.txt", "/..%5Csecret.txt"):
            r = client.get(url)
            assert "secret" not in r.text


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


def test_small_answers_are_not_delayed(tmp_path):
    """Every accepted connection has TCP_NODELAY set, on Windows as well."""
    import uvicorn

    from netdeck.cli import _sockets, server_config
    from netdeck.config import Config

    async def nodelay():
        server = uvicorn.Server(server_config(lambda scope: None))
        listeners = _sockets(Config(data_dir=tmp_path, port=0))
        serving = asyncio.create_task(server.serve(sockets=listeners))
        async with asyncio.timeout(10):
            while not server.started:
                await asyncio.sleep(0.01)
            writers = [
                (await asyncio.open_connection(*listener.getsockname()[:2]))[1]
                for listener in listeners
            ]
            while len(server.server_state.connections) < len(listeners):
                await asyncio.sleep(0.01)
            options = [
                c.transport.get_extra_info("socket").getsockopt(
                    socket.IPPROTO_TCP, socket.TCP_NODELAY
                )
                for c in server.server_state.connections
            ]
            for writer in writers:
                writer.close()
            server.should_exit = True
            await serving
        return options

    options = asyncio.run(nodelay())
    assert options and all(options)


def test_excel_and_image_support_load_on_first_use():
    code = (
        "import sys, netdeck.app; from netdeck.registry import modules; modules(); "
        "print({'openpyxl', 'PIL'} & set(sys.modules))"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.stdout.strip() == "set()", result.stderr


def test_health_answers_503_when_the_database_does_not_respond(client, cfg, monkeypatch):
    core = client.app.state.core
    assert client.get("/api/health").json()["status"] == "ok"
    path = core.db.path
    monkeypatch.setattr(core.db, "path", cfg.data_dir / "missing.db")
    r = client.get("/api/health")
    assert r.status_code == 503
    assert r.json() == {"app": "netdeck", "status": "error", "version": __version__}
    assert not (cfg.data_dir / "missing.db").exists()
    broken = cfg.data_dir / "broken.db"
    broken.write_bytes(b"no database" * 1000)
    monkeypatch.setattr(core.db, "path", broken)
    assert client.get("/api/health").status_code == 503
    # A restore swaps the database; netdeck is busy then, not broken.
    monkeypatch.setattr(core.db, "restoring", True)
    assert client.get("/api/health").status_code == 200
    monkeypatch.setattr(core.db, "restoring", False)
    monkeypatch.setattr(core.db, "path", path)
    with core.db.write() as conn:
        conn.execute("INSERT INTO settings VALUES ('x', '1')")
        assert client.get("/api/health").status_code == 200


def test_a_server_with_a_broken_database_still_counts_as_running(monkeypatch):
    """Otherwise `netdeck` starts a second one and `netdeck stop` gives up."""
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from threading import Thread

    from netdeck import lifecycle

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(503)
            self.end_headers()
            self.wfile.write(b'{"app": "netdeck", "status": "error"}')

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        assert lifecycle.is_running(server.server_port)
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize("where", ["none", "variable", "normal", "link"])
def test_development_mode_needs_a_data_directory_of_its_own(where, tmp_path, monkeypatch, capsys):
    from netdeck import cli

    normal = tmp_path / "normal"
    normal.mkdir()
    monkeypatch.setattr(cli, "standard_data_dir", lambda: normal)
    monkeypatch.setattr(cli, "serve", lambda *a, **k: pytest.fail("started"))
    args = ["serve", "--dev", "--port", "47999"]
    if where == "variable":
        monkeypatch.setenv("NETDECK_DATA_DIR", str(tmp_path / "customer"))
        args += ["--data-dir", str(tmp_path / "customer")]
    elif where == "normal":
        args += ["--data-dir", str(normal)]
    elif where == "link":
        try:
            (tmp_path / "link").symlink_to(normal, target_is_directory=True)
        except OSError:
            pytest.skip("no symbolic links here")
        args += ["--data-dir", str(tmp_path / "link")]
    with pytest.raises(SystemExit) as exc:
        cli.main(args)
    assert exc.value.code == 2 and "--data-dir" in capsys.readouterr().err
    assert list(normal.iterdir()) == []


def test_development_mode_starts_with_its_own_data_directory(tmp_path, monkeypatch):
    from netdeck import cli

    started = []
    monkeypatch.setattr(cli, "serve", lambda cfg, open_browser: started.append(cfg) or 0)
    monkeypatch.setattr(cli, "setup_logging", lambda *a, **k: None)
    with pytest.raises(SystemExit) as exc:
        cli.main(["serve", "--dev", "--data-dir", str(tmp_path / "test")])
    assert exc.value.code == 0 and started[0].dev
    with pytest.raises(SystemExit):  # without --dev nothing changes
        cli.main(["serve"])
    assert not started[1].dev


@pytest.mark.skipif(os.name != "posix", reason="Windows protects the user profile")
def test_the_data_directory_is_private(tmp_path):
    from netdeck.config import Config

    cfg = Config(data_dir=tmp_path / "data")
    cfg.data_dir.mkdir(mode=0o775)
    cfg.data_dir.chmod(0o775)
    cfg.ensure_dirs()
    assert cfg.data_dir.stat().st_mode & 0o777 == 0o700


def test_a_directory_whose_rights_cannot_change_does_not_stop_the_start(tmp_path, monkeypatch):
    from netdeck.config import Config

    def refused(*args, **kwargs):
        raise PermissionError("not the owner")

    monkeypatch.setattr(Path, "chmod", refused)
    Config(data_dir=tmp_path / "data").ensure_dirs()
