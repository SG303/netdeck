from __future__ import annotations

import http.client
import json
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime

from netdeck import lifecycle

TOKEN_HEADER = lifecycle.TOKEN_HEADER


def test_shutdown_needs_the_token(client):
    calls = []
    client.app.state.request_exit = lambda: calls.append(1)
    token = client.app.state.shutdown_token
    assert client.post("/api/system/shutdown", json={}).status_code == 403
    r = client.post("/api/system/shutdown", json={}, headers={TOKEN_HEADER: "wrong"})
    assert r.status_code == 403
    assert calls == []
    r = client.post("/api/system/shutdown", json={}, headers={TOKEN_HEADER: token})
    assert r.status_code == 202
    assert calls == [1]


def test_shutdown_from_another_site_is_rejected_even_with_token(client):
    calls = []
    client.app.state.request_exit = lambda: calls.append(1)
    token = client.app.state.shutdown_token
    for headers in (
        {"Origin": "https://evil.example.com"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Content-Type": "text/plain"},
    ):
        r = client.post(
            "/api/system/shutdown", content="{}", headers={TOKEN_HEADER: token, **headers}
        )
        assert r.status_code == 403
    r = client.get("/api/system/shutdown", headers={TOKEN_HEADER: token})
    assert r.status_code != 202
    assert calls == []


def test_shutdown_without_a_stop_hook_is_refused(client):
    token = client.app.state.shutdown_token
    r = client.post("/api/system/shutdown", json={}, headers={TOKEN_HEADER: token})
    assert r.status_code == 409


def test_runtime_file_round_trip(tmp_path):
    lifecycle.write_runtime(tmp_path, 47810, "abc")
    info = lifecycle.read_runtime(tmp_path)
    assert info is not None
    assert info["port"] == 47810 and info["token"] == "abc"
    lifecycle.remove_runtime(tmp_path, "other")  # a newer server's file stays
    assert lifecycle.read_runtime(tmp_path) is not None
    lifecycle.remove_runtime(tmp_path, "abc")
    assert lifecycle.read_runtime(tmp_path) is None


def test_broken_runtime_file_is_ignored(tmp_path):
    lifecycle.runtime_path(tmp_path).write_text("{not json", encoding="utf-8")
    assert lifecycle.read_runtime(tmp_path) is None
    lifecycle.runtime_path(tmp_path).write_text('{"pid": "1"}', encoding="utf-8")
    assert lifecycle.read_runtime(tmp_path) is None


def test_stop_when_nothing_runs(tmp_path, monkeypatch):
    monkeypatch.setattr(lifecycle, "is_running", lambda port=0: False)
    assert lifecycle.stop_server(tmp_path) is False


def test_stale_runtime_file_is_removed(tmp_path, monkeypatch):
    monkeypatch.setattr(lifecycle, "is_running", lambda port=0: False)
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait()
    lifecycle.runtime_path(tmp_path).write_text(
        json.dumps({"pid": dead.pid, "port": 47810, "token": "x"}), encoding="utf-8"
    )
    assert lifecycle.stop_server(tmp_path) is False
    assert not lifecycle.runtime_path(tmp_path).exists()


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _call(port: int, method: str, path: str, body: dict | None = None) -> dict:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    host = f"localhost:{port}"
    headers = {"Host": host, "Origin": f"http://{host}", "Content-Type": "application/json"}
    conn.request(method, path, body=json.dumps(body) if body is not None else None, headers=headers)
    payload = json.loads(conn.getresponse().read())
    conn.close()
    return payload


def test_stop_a_real_server_cleanly(cfg):
    """`netdeck stop` ends a real server process through its lifespan shutdown."""
    port = _free_port()
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "netdeck",
            "serve",
            "--dev",
            "--port",
            str(port),
            "--no-browser",
            "--data-dir",
            str(cfg.data_dir),
            "--static-dir",
            str(cfg.static_dir),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    # Reap the child as soon as it exits, so the POSIX PID check sees it gone.
    threading.Thread(target=proc.wait, daemon=True).start()
    try:
        deadline = time.monotonic() + 60
        while lifecycle.read_runtime(cfg.data_dir) is None:
            assert proc.poll() is None, "server exited early"
            assert time.monotonic() < deadline, "server did not start"
            time.sleep(0.2)
        session = _call(
            port,
            "POST",
            "/api/m/ping/sessions",
            {"name": "Stop test", "format": "paste", "content": "192.0.2.1 gone"},
        )
        time.sleep(0.05)
        before_stop = datetime.now(UTC).isoformat(timespec="milliseconds")

        assert lifecycle.stop_server(cfg.data_dir, timeout=30) is True

        assert proc.wait(5) == 0
        assert not lifecycle.runtime_path(cfg.data_dir).exists()
        log = (cfg.log_dir / "netdeck.log").read_text(encoding="utf-8")
        assert "netdeck stopped" in log
        db = sqlite3.connect(cfg.db_path)
        (heartbeat,) = db.execute(
            "SELECT heartbeat_at FROM ping_sessions WHERE id = ?", (session["id"],)
        ).fetchone()
        db.close()
        assert heartbeat >= before_stop  # written during the shutdown
    finally:
        if proc.poll() is None:
            proc.kill()
