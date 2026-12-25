"""Ping monitor through the API, with a fake network (see conftest.fake_network)."""

import time

from conftest import make_client, speed_up, wait_for


def create(client, content, name="Switch-Tausch", **extra):
    body = {"format": "paste", "content": content, "name": name, **extra}
    response = client.post("/api/m/ping/sessions", json=body)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def snapshot(client, sid):
    return client.get(f"/api/m/ping/sessions/{sid}").json()


def by_name(snap):
    return {t["name"]: t for t in snap["targets"]}


def test_preparation_baseline_and_groups(client, fake_network):
    fake_network.update({"192.0.2.10", "192.0.2.11"})
    sid = create(client, "192.0.2.10 core\n192.0.2.11 edge\n192.0.2.1 never")
    # the baseline is refused before three rounds
    assert client.post(f"/api/m/ping/sessions/{sid}/baseline", json={}).status_code == 409
    speed_up(client, sid)
    wait_for(lambda: snapshot(client, sid)["session"]["rounds"] >= 3)
    snap = snapshot(client, sid)
    assert snap["counts"]["prep_up"] == 2 and snap["counts"]["prep_down"] == 1

    assert client.post(f"/api/m/ping/sessions/{sid}/baseline", json={}).status_code == 200
    snap = snapshot(client, sid)
    assert snap["session"]["status"] == "running"
    assert by_name(snap)["never"]["group"] == "before"
    assert by_name(snap)["core"]["group"] == "back"

    fake_network.discard("192.0.2.11")
    wait_for(lambda: by_name(snapshot(client, sid))["edge"]["group"] == "missing")
    edge = by_name(snapshot(client, sid))["edge"]
    assert edge["down_since"] is not None

    fake_network.add("192.0.2.11")
    wait_for(lambda: by_name(snapshot(client, sid))["edge"]["back_since"])
    snap = snapshot(client, sid)
    assert by_name(snap)["edge"]["group"] == "back"
    assert snap["counts"]["missing"] == 0
    assert snap["timeline"]["baseline_up"] == 2


def test_target_added_after_baseline_gets_own_baseline(client, fake_network):
    fake_network.add("192.0.2.10")
    sid = create(client, "192.0.2.10 core")
    speed_up(client, sid)
    wait_for(lambda: snapshot(client, sid)["session"]["rounds"] >= 3)
    client.post(f"/api/m/ping/sessions/{sid}/baseline", json={})
    fake_network.add("192.0.2.20")
    r = client.post(
        f"/api/m/ping/sessions/{sid}/targets",
        json={"format": "paste", "content": "192.0.2.20 late"},
    )
    assert r.status_code == 200 and r.json()["added"] == 1
    wait_for(lambda: by_name(snapshot(client, sid))["late"]["baseline_state"] == "up")
    late = by_name(snapshot(client, sid))["late"]
    assert late["is_new"] is True and late["group"] == "back"


def test_invalid_rows_need_confirmation(client):
    body = {"format": "paste", "content": "192.0.2.1\n192.0.2.999", "name": "x"}
    assert client.post("/api/m/ping/sessions", json=body).status_code == 422
    body["accept_skips"] = True
    assert client.post("/api/m/ping/sessions", json=body).status_code == 201


def test_limits(client, monkeypatch):
    from netdeck.modules.ping import routes

    r = client.post(
        "/api/m/ping/sessions",
        json={"format": "paste", "content": "192.0.2.0/22\n198.51.100.0/29", "name": "big"},
    )
    assert r.status_code == 422 and "1024" in r.json()["detail"]
    monkeypatch.setattr(routes, "MAX_ACTIVE_TARGETS", 3)
    create(client, "192.0.2.1\n192.0.2.2", name="a")
    r = client.post(
        "/api/m/ping/sessions",
        json={"format": "paste", "content": "192.0.2.3\n192.0.2.4", "name": "b"},
    )
    assert r.status_code == 422 and "gleichzeitig" in r.json()["detail"]


def test_tcp_target_with_local_port(client):
    import socket

    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()
    port = server.getsockname()[1]
    sid = create(client, f"127.0.0.1 web {port}")
    speed_up(client, sid)
    wait_for(lambda: snapshot(client, sid)["targets"][0]["state"] == "up")
    server.close()
    wait_for(lambda: snapshot(client, sid)["targets"][0]["state"] == "down")


def test_several_sessions_close_and_delete(client, fake_network):
    fake_network.add("192.0.2.10")
    a = create(client, "192.0.2.10", name="a")
    b = create(client, "192.0.2.10", name="b")
    services = client.app.state.services["ping"]
    assert set(services.runners) == {a, b}
    assert client.post(f"/api/m/ping/sessions/{a}/close", json={}).status_code == 200
    assert set(services.runners) == {b}
    snap = snapshot(client, a)
    assert snap["session"]["status"] == "closed" and snap["session"]["closed_at"]
    assert (
        client.post(
            f"/api/m/ping/sessions/{a}/targets", json={"format": "paste", "content": "192.0.2.9"}
        ).status_code
        == 409
    )
    assert client.request("DELETE", f"/api/m/ping/sessions/{b}", json={}).status_code == 200
    assert client.get(f"/api/m/ping/sessions/{b}").status_code == 404
    summary = client.get("/api/m/ping/summary").json()
    assert [s["name"] for s in summary["sessions"]] == ["a"]
    assert summary["active_targets"] == 0


def test_restart_resumes_sessions_with_unknown_gap(cfg, fake_network):
    fake_network.add("192.0.2.10")
    with make_client(cfg) as c:
        sid = create(c, "192.0.2.10 core")
        speed_up(c, sid)
        wait_for(lambda: snapshot(c, sid)["targets"][0]["state"] == "up")
    time.sleep(0.2)
    with make_client(cfg) as c:
        assert sid in c.app.state.services["ping"].runners
        snap = snapshot(c, sid)
        assert len(snap["gaps"]) == 1 and snap["gaps"][0]["reason"] == "restart"
        assert snap["targets"][0]["state"] == "up"  # the last known state is kept


def test_sleep_gap_resets_counters(client, fake_network):
    sid = create(client, "192.0.2.10 core")
    svc = client.app.state.services["ping"]
    now = time.time()
    svc.record_gap(now - 120, now)
    snap = snapshot(client, sid)
    assert snap["gaps"][0]["reason"] == "sleep"
    assert 119 < snap["gaps"][0]["seconds"] < 121
    assert svc.runners[sid].epoch == 1


def test_overview_keeps_counts_of_closed_sessions(client, fake_network):
    fake_network.add("192.0.2.10")

    def counts():
        sessions = client.get("/api/m/ping/summary").json()["sessions"]
        return {s["name"]: s["counts"] for s in sessions}

    sid = create(client, "192.0.2.10 core\n192.0.2.11 edge", name="Alt")
    client.post(f"/api/m/ping/sessions/{sid}/close", json={})
    first = counts()["Alt"]
    assert first["targets"] == 2
    assert counts()["Alt"] == first == snapshot(client, sid)["counts"]
    # SQLite reuses the id of a deleted session; its counts must not survive.
    client.request("DELETE", f"/api/m/ping/sessions/{sid}", json={})
    assert create(client, "192.0.2.10 core", name="Neu") == sid
    client.post(f"/api/m/ping/sessions/{sid}/close", json={})
    assert counts()["Neu"]["targets"] == 1


def test_executor_is_allocated_on_demand_and_released_when_idle(client, fake_network):
    svc = client.app.state.services["ping"]
    assert svc._executor is None
    fake_network.add("192.0.2.10")
    sid = create(client, "192.0.2.10 core", name="Temp")
    assert svc._executor is not None
    client.post(f"/api/m/ping/sessions/{sid}/close", json={})
    assert svc._executor is None
    sid2 = create(client, "192.0.2.10 core", name="Temp2")
    assert svc._executor is not None
    client.request("DELETE", f"/api/m/ping/sessions/{sid2}", json={})
    assert svc._executor is None
