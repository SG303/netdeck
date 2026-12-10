from __future__ import annotations

import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from netdeck.app import create_app
from netdeck.config import Config
from netdeck.modules.ping import probe

ORIGIN = "http://localhost:47800"

# Fake network for the monitor tests: addresses in this set answer ICMP.
REACHABLE: set[str] = set()


def fake_icmp(ip: str, timeout_s: float) -> float | None:
    return 0.5 if ip in REACHABLE else None


@pytest.fixture
def cfg(tmp_path: Path) -> Config:
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text(
        "<!doctype html><html><head><script>window.boot = 1;</script></head>"
        "<body>netdeck</body></html>",
        encoding="utf-8",
    )
    return Config(data_dir=tmp_path / "data", static_dir=static)


@pytest.fixture
def fake_network(monkeypatch: pytest.MonkeyPatch) -> Iterator[set[str]]:
    REACHABLE.clear()
    monkeypatch.setattr(probe, "icmp_probe", fake_icmp)
    yield REACHABLE
    REACHABLE.clear()


@pytest.fixture
def client(cfg: Config, fake_network: set[str]) -> Iterator[TestClient]:
    with make_client(cfg) as c:
        yield c


def make_client(cfg: Config) -> TestClient:
    return TestClient(
        create_app(cfg),
        base_url="http://localhost:47800",
        headers={"Origin": ORIGIN, "Sec-Fetch-Site": "same-origin"},
    )


def speed_up(client: TestClient, session_id: int, interval: float = 0.05) -> None:
    """Shorten the probe interval of a running session for tests."""
    client.app.state.services["ping"].runners[session_id].interval_s = interval


def wait_for(predicate, timeout: float = 5.0, step: float = 0.05):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = predicate()
        if result:
            return result
        time.sleep(step)
    raise AssertionError("condition not reached in time")
