"""Release smoke test: start the installed netdeck, check /api/health and
ping 127.0.0.1 through a real ping session (the Windows ICMP API on Windows).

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
        print("OK")
    finally:
        proc.terminate()
        try:
            proc.wait(15)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    main()
