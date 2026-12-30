"""Agent access: the key, the browser checks and the tools of every module."""

import hashlib
import json
import re
from datetime import date

import pytest

from conftest import make_client, wait_for

ACCEPT = {"Accept": "application/json, text/event-stream"}
OLD = "10 0011.2233.4401 dynamic Gi1\n10 0011.2233.4402 dynamic Gi2"
NEW = "10 0011.2233.4401 dynamic Gi1"


class Agent:
    """A minimal MCP client. Like real agents, it sends no Origin header."""

    def __init__(self, client, write=True):
        self.http = client
        self.key = client.put("/api/system/agent", json={"enabled": True}).json()["key"]
        if write:
            assert client.put("/api/system/agent/write", json={"write": True}).is_success

    def post(self, method, params=None, **headers):
        body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
        sent = {"Authorization": f"Bearer {self.key}", **ACCEPT, **headers}
        request = self.http.build_request("POST", "/mcp", json=body, headers=sent)
        for name in ("origin", "sec-fetch-site"):
            if name not in {h.lower() for h in headers}:
                del request.headers[name]
        return self.http.send(request)

    def raw(self, tool, **arguments):
        r = self.post("tools/call", {"name": tool, "arguments": arguments})
        assert r.status_code == 200, r.text
        return r.json()["result"]

    def __call__(self, tool, **arguments):
        result = self.raw(tool, **arguments)
        assert not result.get("isError"), result
        return json.loads(result["content"][0]["text"])

    def error(self, tool, **arguments):
        result = self.raw(tool, **arguments)
        assert result.get("isError"), result
        return result["content"][0]["text"]


@pytest.fixture
def agent(client):
    return Agent(client)


def test_off_by_default_and_key_is_replaced(client, cfg):
    assert client.get("/api/system").json()["agent"] == {
        "enabled": False,
        "write": False,
        "url": "http://localhost:47800/mcp",
    }
    assert client.post("/mcp", json={}).status_code == 404
    agent = Agent(client)
    assert agent.post("tools/list").status_code == 200
    assert client.get("/api/system").json()["agent"]["enabled"]
    assert agent.key not in "".join(
        p.read_text("utf-8", "replace") for p in cfg.data_dir.iterdir() if p.is_file()
    )
    old, agent.key = agent.key, "wrong"
    assert agent.post("tools/list").status_code == 401
    assert agent.post("tools/list", Authorization="").status_code == 401
    new = Agent(client)
    agent.key = old
    assert agent.post("tools/list").status_code == 401
    assert new.post("tools/list").status_code == 200
    client.put("/api/system/agent", json={"enabled": False})
    assert new.post("tools/list").status_code == 404


def names(agent):
    return {t["name"] for t in agent.post("tools/list").json()["result"]["tools"]}


def test_a_new_key_only_reads_until_writing_is_allowed(client):
    agent = Agent(client, write=False)
    assert client.get("/api/system").json()["agent"]["write"] is False
    assert {"desk_search", "mac_compare", "ping_check_targets"} <= names(agent)
    assert not {"desk_create", "ping_close_session", "sketch_change"} & names(agent)
    assert agent("desk_search")["total"] == 0
    refused = agent.post("tools/call", {"name": "desk_create", "arguments": {"title": "x"}}).json()
    assert "error" in refused or refused["result"]["isError"]
    assert agent("desk_search")["total"] == 0

    on = client.put("/api/system/agent/write", json={"write": True}).json()
    assert on == {"enabled": True, "write": True, "key": None}
    agent("desk_create", title="Erlaubt")
    client.put("/api/system/agent/write", json={"write": False})
    assert "desk_create" not in names(agent)
    # A replaced key starts without the right again.
    client.put("/api/system/agent/write", json={"write": True})
    assert "desk_create" not in names(Agent(client, write=False))


def test_the_key_of_an_older_version_keeps_writing(client, cfg):
    """netdeck 0.17.1 stored nothing but the hash."""
    key = "key-of-0-17-1"
    (cfg.data_dir / "agent-key").write_text(
        hashlib.sha256(key.encode()).hexdigest(), encoding="ascii"
    )
    agent = Agent.__new__(Agent)
    agent.http, agent.key = client, key
    assert client.get("/api/system").json()["agent"]["write"] is True
    agent("desk_create", title="Wie bisher")


def test_a_key_that_may_write_still_fits_an_older_version(client, cfg):
    agent = Agent(client)
    stored = (cfg.data_dir / "agent-key").read_text("ascii").strip()
    assert stored == hashlib.sha256(agent.key.encode()).hexdigest()
    client.put("/api/system/agent/write", json={"write": False})
    # An older version does not know the limit, so it must not accept the key.
    assert (cfg.data_dir / "agent-key").read_text("ascii").strip() != stored


def test_the_right_to_write_needs_a_key(client):
    assert client.put("/api/system/agent/write", json={"write": True}).status_code == 409
    assert not client.get("/api/system").json()["agent"]["enabled"]


def test_browsers_and_foreign_hosts_stay_out(agent):
    assert agent.post("tools/list", Origin="https://evil.example.com").status_code == 403
    assert agent.post("tools/list", **{"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert agent.post("tools/list", Host="evil.example.com").status_code == 421
    assert agent.post("tools/list", **{"Content-Type": "text/plain"}).status_code == 403
    auth = {"Authorization": f"Bearer {agent.key}"}
    assert agent.http.get("/mcp", headers=auth).status_code == 405
    assert agent.http.get("/.well-known/oauth-protected-resource").status_code == 404


def test_key_survives_a_restart_and_a_restore(cfg, fake_network):
    with make_client(cfg) as client:
        backup = client.post("/api/backups", json={}).json()["name"]
        key = Agent(client).key
    with make_client(cfg) as client:
        agent = Agent.__new__(Agent)
        agent.http, agent.key = client, key
        assert agent.post("tools/list").status_code == 200
        agent("desk_create", title="Nach der Sicherung")
        restored = client.post("/api/backups/restore", json={"name": backup})
        assert restored.status_code == 200
        assert agent("desk_search")["total"] == 0


def test_tools_are_described_and_none_deletes(agent):
    listed = {t["name"]: t for t in agent.post("tools/list").json()["result"]["tools"]}
    assert {n.split("_")[0] for n in listed} == {"desk", "ping", "mac", "survey", "sketch"}
    assert not [n for n in listed if re.search("delete|remove|discard", n)]
    assert all(t["description"] for t in listed.values())
    link = listed["sketch_create"]["inputSchema"]["$defs"]["Link"]
    assert link["required"] == ["from", "to"]
    survey = [t for n, t in listed.items() if n.startswith("survey")]
    assert all(t["annotations"]["readOnlyHint"] for t in survey)
    final = {n for n, t in listed.items() if t["annotations"].get("destructiveHint")}
    assert final == {"ping_capture_baseline", "ping_close_session"}


def test_desk(agent):
    note = agent(
        "desk_create",
        title="Umbau",
        customer="Beispiel AG",
        body="## Plan\n- [ ] Offerte",
        project=True,
    )
    task = agent("desk_create", kind="task", title="Rückruf", in_project=note["id"])
    found = agent("desk_search", query="offerte")
    assert found["total"] == 1 and "Offerte" in found["items"][0]["excerpt"]
    agent("desk_add_task", entry_id=note["id"], text="Racks prüfen", heading="## Plan")
    tasks = agent("desk_tasks")["tasks"]
    assert [t["text"] for t in tasks] == ["Offerte", "Racks prüfen", "Rückruf"]
    line = {k: tasks[0][k] for k in ("entry_id", "line", "expected")}
    agent("desk_check_line", **line)
    assert "geändert" in agent.error("desk_check_line", **line)
    waiting = agent(
        "desk_update",
        entry_id=task["id"],
        revision=1,
        status="waiting",
        follow_up="2026-02-01",
    )
    assert waiting["follow_up"] == "2026-02-01" and waiting["in_project"] == note["id"]
    assert "409" in agent.error("desk_update", entry_id=task["id"], revision=1, title="x")
    assert len(agent("desk_tasks", customer="beispiel ag")["tasks"]) == 1

    current = agent("desk_get", entry_id=note["id"])
    assert current["body"] == "## Plan\n- [x] Offerte\n- [ ] Racks prüfen"
    edit = {"entry_id": note["id"], "revision": current["revision"]}
    assert "2 times" in agent.error("desk_edit_text", **edit, old_text="- [", new_text="")
    assert "emptied" in agent.error(
        "desk_edit_text", **edit, old_text=current["body"], new_text=" "
    )
    agent("desk_edit_text", **edit, old_text="Racks", new_text="Schränke")
    current = agent("desk_get", entry_id=note["id"])
    assert "Schränke prüfen" in current["body"] and current["customer"] == "Beispiel AG"
    assert current["project"] and [m["id"] for m in current["members"]] == [task["id"]]
    assert agent("desk_choices")["customers"] == ["Beispiel AG"]
    dashboard = agent("desk_dashboard")
    assert dashboard["projects"]
    assert [t["text"] for t in dashboard["due"]] == ["Rückruf"]
    agent("desk_append_daily", text="- [ ] Später ⏳ 2999-01-01")
    planned = agent("desk_tasks")["tasks"][-1]
    assert (planned["date"], planned["group"]) == ("2999-01-01", "planned")


def test_daily_note(agent):
    assert agent("desk_get_daily") == {"date": date.today().isoformat(), "exists": False}
    agent("desk_append_daily", text="Erste Zeile", day="2026-01-05")
    entry = agent("desk_append_daily", text="- [ ] Zweite", day="2026-01-05")
    assert agent("desk_get_daily", day="2026-01-05")["body"] == "Erste Zeile\n- [ ] Zweite"
    edit = {"entry_id": entry["id"], "revision": entry["revision"]}
    agent("desk_edit_text", **edit, old_text="Erste", new_text="Neue")
    assert agent("desk_get", entry_id=entry["id"])["body"].startswith("Neue Zeile")


def test_changes_reach_open_tabs(agent):
    sent = []
    broker = agent.http.app.state.core.broker
    publish = broker.publish
    broker.publish = lambda *args: (sent.append(args), publish(*args))
    entry = agent("desk_create", title="Neu")
    # A daily backup may announce itself at the same time.
    desk = [args for args in sent if args[0].startswith("desk.")]
    assert desk == [("desk.changed", {"id": entry["id"], "revision": 1, "client": "agent"})]


def test_ping(agent, fake_network):
    fake_network.add("192.0.2.1")
    assert agent("ping_check_targets", content="192.0.2.1\nnot/valid")["invalid"] == 1
    assert "ausgelassen" in agent.error(
        "ping_create_session", name="Umbau", content="192.0.2.1\nnot/valid"
    )
    made = agent("ping_create_session", name="Umbau", content="192.0.2.1 Core\n192.0.2.2")
    session = {"session_id": made["id"]}
    assert "Messrunden" in agent.error("ping_capture_baseline", **session)
    agent.http.app.state.services["ping"].runners[made["id"]].interval_s = 0.05
    wait_for(lambda: agent("ping_session", **session)["session"]["rounds"] >= 3)
    agent("ping_capture_baseline", **session)
    data = agent("ping_session", **session, group="before")
    assert [t["address"] for t in data["targets"]] == ["192.0.2.2"] and "events" not in data
    assert agent("ping_add_targets", **session, content="192.0.2.3") == {"added": 1}
    agent("ping_update_session", **session, customer="Beispiel AG")
    agent("ping_close_session", **session)
    listed = agent("ping_sessions")["sessions"][0]
    assert listed["status"] == "closed" and listed["customer"] == "Beispiel AG"


def test_mac(agent):
    assert agent("mac_check_capture", raw=OLD)["entries"] == 2
    quick = agent("mac_compare", before=OLD, after=NEW)
    assert quick["counts"] == {"Korrekt": 1, "Fehlend": 1} and quick["total"] == 1
    assert agent("mac_plans") == {"plans": []}

    plan = {"plan_id": agent("mac_create_plan", name="Umbau", notes="intern")["id"]}
    agent("mac_add_switch", **plan, revision=1, name="A", side="before", peer="B")
    agent("mac_add_switch", **plan, revision=2, name="B", side="after")
    assert "No switch" in agent.error(
        "mac_add_capture", **plan, revision=3, switch="B", side="before", raw=OLD
    )
    agent("mac_add_capture", **plan, revision=3, switch="A", side="before", raw=OLD)
    done = agent("mac_add_capture", **plan, revision=4, switch="B", side="after", raw=NEW)
    assert done["status"] == "active" and done["counts"] == {"Korrekt": 1, "Fehlend": 1}
    assert "409" in agent.error("mac_update_plan", **plan, revision=4, name="alt")

    row = agent("mac_results", **plan)["rows"][0]
    assert row["status"] == "Fehlend"
    finding = {"key": row["key"], "state": "Geklärt", "comment": "Abgebaut"}
    agent("mac_review", **plan, revision=5, findings=[finding])
    done = agent("mac_review", **plan, revision=6, findings=[{"key": row["key"], "note": "ok"}])
    assert done["unresolved"] == 0
    row = agent("mac_results", **plan, search="abgebaut")["rows"][0]
    assert row["state"] == "Geklärt" and row["note"] == "ok"

    agent("mac_update_plan", **plan, revision=7, vlans={"10": "20"})
    data = agent("mac_plan", **plan)
    assert data["vlans"] == {"10": "20"} and data["notes"] == "intern"
    assert [s["captures"] for s in data["switches"]] == [1, 1]
    assert "0011.2233" not in json.dumps(data)
    assert "bestätigen" in agent.error("mac_close_plan", **plan, revision=8)
    assert agent("mac_close_plan", **plan, revision=8, confirm=True)["status"] == "closed"
    assert agent("mac_reopen_plan", **plan, revision=9)["status"] == "active"


def test_survey_is_readable(agent):
    http, api = agent.http, "/api/m/survey/projects"
    template = http.get("/api/m/survey/templates").json()[0]["id"]
    body = {"name": "Aufnahme", "customer": "Beispiel AG", "template": template}
    project = http.post(api, json=body).json()["id"]
    question = "project:general.brief.reason"
    changes = {
        "revision": 1,
        "sites": {"a" * 32: "Hauptsitz"},
        "answers": {question: {"state": "answered", "value": "Ablösung", "comment": "intern"}},
    }
    saved = http.patch(f"{api}/{project}", json=changes)
    assert saved.status_code == 200, saved.text

    assert agent("survey_projects")["projects"][0]["name"] == "Aufnahme"
    data = agent("survey_project", project_id=project)
    assert data["sites"] == {"a" * 32: "Hauptsitz"} and data["progress"]["done"] == 1
    answers = agent("survey_answers", project_id=project)
    assert answers["total"] == 1
    assert answers["rows"][0]["answer"] == "Ablösung"
    assert answers["rows"][0]["comment"] == "intern"
    opened = agent("survey_answers", project_id=project, state="open", limit=3)
    assert opened["total"] > 3 and len(opened["rows"]) == 3
    report = agent("survey_report", project_id=project)
    assert "Fragen und Antworten" in report["public"]
    assert "404" in agent.error("survey_photo", project_id=project, photo_id="missing")


def test_images(agent):
    import base64
    import io

    from PIL import Image

    raw = io.BytesIO()
    Image.new("RGB", (4, 4)).save(raw, format="PNG")
    encoded = base64.b64encode(raw.getvalue()).decode()
    path = agent.http.post("/api/m/desk/images", json={"image": encoded}).json()["path"]
    content = agent.raw("desk_image", name=path.removeprefix("images/"))["content"][0]
    assert content["mimeType"] == "image/png" and content["data"] == encoded


def test_log_has_no_record_content(agent, caplog):
    with caplog.at_level("INFO"):
        agent("desk_create", title="GEHEIM")
        agent.error("desk_create", title="GEHEIM", status="GEHEIM")
        agent("desk_search", query="GEHEIM", customer="GEHEIM")
    assert "Agent: POST /api/m/desk/entries" in caplog.text
    assert "GEHEIM" not in caplog.text
