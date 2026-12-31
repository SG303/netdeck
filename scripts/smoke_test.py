"""Release smoke test: start the installed netdeck, check /api/health, ping
127.0.0.1 through a real ping session (the Windows ICMP API on Windows) and
stop it with `netdeck stop`.

Usage: python scripts/smoke_test.py [netdeck executable]
Only uses the standard library, so it runs outside the project environment.
"""

from __future__ import annotations

import http.client
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time

PORT = 47800
HOST = f"localhost:{PORT}"


def call(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=5)
    headers = {"Host": HOST}
    data = None
    if body is not None:
        data = json.dumps(body)
        headers.update({"Content-Type": "application/json", "Origin": f"http://{HOST}"})
    conn.request(method, path, body=data, headers=headers)
    response = conn.getresponse()
    payload = json.loads(response.read() or b"{}")
    conn.close()
    return response.status, payload


def wait(predicate, timeout: float, what: str):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            result = predicate()
            if result:
                return result
        except OSError:
            pass
        time.sleep(0.5)
    raise SystemExit(f"FAILED: {what}")


def remove(path: str) -> None:
    """Delete the data directory. Never fails, so it cannot hide a test error."""
    for _ in range(10):
        try:
            shutil.rmtree(path)
            return
        except OSError as error:
            # Windows can hold files open for a moment after the server has exited.
            last = error
            time.sleep(0.5)
    print(f"warning: could not remove {path}: {last}")


def main() -> None:
    exe = sys.argv[1] if len(sys.argv) > 1 else shutil.which("netdeck")
    if not exe:
        raise SystemExit("netdeck executable not found")
    data_dir = tempfile.mkdtemp(prefix="netdeck-smoke-")
    proc = subprocess.Popen([exe, "serve", "--no-browser", "--data-dir", data_dir])
    try:
        health = wait(lambda: call("GET", "/api/health")[1], 60, "no answer on /api/health")
        print("health:", health)
        assert health.get("status") == "ok", health
        status, created = call(
            "POST",
            "/api/m/ping/sessions",
            {"name": "Smoke test", "format": "paste", "content": "127.0.0.1 loopback"},
        )
        assert status == 201, (status, created)
        sid = created["id"]

        def target_up():
            _, detail = call("GET", f"/api/m/ping/sessions/{sid}")
            target = detail["targets"][0]
            return target if target["state"] == "up" else None

        target = wait(target_up, 30, "127.0.0.1 did not become reachable")
        print("ping 127.0.0.1:", target["state"], target["method"], target["runtime"])
        # Reap the server as soon as it exits, so the POSIX PID check sees it gone.
        threading.Thread(target=proc.wait, daemon=True).start()
        stop = subprocess.run([exe, "--data-dir", data_dir, "stop"], timeout=60)
        assert stop.returncode == 0, "netdeck stop failed"
        assert proc.wait(15) == 0, "server did not exit cleanly"
        print("netdeck stop: OK")
        print("OK")
    finally:
        proc.terminate()
        try:
            proc.wait(15)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        remove(data_dir)


if __name__ == "__main__":
    main()
