"""End-to-end API tests for a survey project and its frozen library."""

from copy import deepcopy

import pytest

from conftest import make_client
from netdeck.modules.survey import routes
from netdeck.modules.survey.library import Library, bundled

BASE = "/api/m/survey/projects"
A, B, ROOM, RACK = (str(i) * 32 for i in range(4))


def create(client, template="template.intro"):
    response = client.post(
        BASE, json={"name": "Aufnahme", "customer": "Demo", "template": template}
    )
    assert response.status_code == 201, response.text
    return f"{BASE}/{response.json()['id']}"


def answer(value):
    return {"state": "answered", "value": value}


def save(client, path, revision, **changes):
    response = client.patch(path, json=dict(revision=revision, **changes))
    assert response.status_code == 200, response.text
    assert response.json()["revision"] == revision + 1
    return response.json()["evaluation"]


def room_question(client):
    """The bundled catalog has no room reference, but personal questions can use one."""
    url = "/api/m/survey/library"
    current = client.get(url).json()
    custom = dict(
        bundled().questions["lan.ports.used"],
        id="personal.questions.room",
        title="In welchem Raum steht der Verteiler?",
        answer={"type": "object_reference", "allow_unknown": True, "object_type": "room"},
    )
    body = dict(
        revision=current["revision"],
        generation=current["generation"],
        personal={"format_version": "1.2", "questions": [custom]},
    )
    response = client.put(url, json=body)
    assert response.is_success, response.text
    return custom["id"]


def test_overrides_and_revisions(client):
    url = create(client)
    key = "general.evidence.issues"
    result = save(
        client,
        url,
        1,
        sites={A: "Nord", B: "Süd"},
        answers={"project:" + key: answer(False), A + ":" + key: answer(True)},
    )
    rows = [x for x in result["rows"] if x["id"] == key]
    assert [(x["context"], x["source"]) for x in rows] == [(A, A), (B, "project")]
    assert result["done"] == 2
    assert len([x for x in result["rows"] if x["id"] == "general.brief.goal"]) == 1
    stale = client.patch(url, json={"revision": 1, "fields": {"notes": "Stale"}})
    assert stale.status_code == 409
    assert client.get(url).json()["data"]["fields"]["notes"] == ""
    result = save(client, url, 2, answers={A + ":" + key: {"state": "unknown", "later": True}})
    assert result["done"] == 1 and result["later"] == 1
    assert save(client, url, 3, answers={A + ":" + key: None})["done"] == 2


def test_all_types_after_restart_and_restore(cfg, fake_network):
    values = {
        "project:general.evidence.issues": False,
        "project:general.brief.goal": "Ziel",
        "project:security.zones.owner": "Betrieb",
        "project:general.brief.kind": ["expand", "replace"],
        "project:commercial.terms.deadline": "2027-04-01",
        "project:general.brief.contacts": [{"field_1": "Leitung"}],
        "project:general.evidence.evidence": "outstanding",
        RACK + ":lan.ports.strategy": "used",
        RACK + ":lan.ports.used": 0,
        RACK + ":passive.copper.runs": [0, 25.5],
        RACK + ":personal.questions.room": ROOM,
    }
    with make_client(cfg) as client:
        room_question(client)
        url = create(client, "template.full")
        data = client.get(url).json()["data"]
        scope = data["fields"]["scope"]
        scope["include"] = [k.split(":")[1] for k in values]
        save(
            client,
            url,
            1,
            sites={A: "Nord"},
            objects={
                ROOM: dict(site=A, name="Raum", kind="room"),
                RACK: dict(site=A, name="R1", kind="rack"),
            },
            fields={
                "scope": scope,
                "notes": "intern",
                "position": {"context": RACK, "view": "technical"},
            },
            answers={k: answer(v) for k, v in values.items()},
        )
        backup = client.post("/api/backups", json={}).json()
    with make_client(cfg) as client:
        original = client.get(url).json()
        assert original["evaluation"]["done"] == 10
        assert original["data"]["fields"]["position"]["context"] == RACK
        assert {k: v["value"] for k, v in original["data"]["answers"].items()} == values
        assert client.request("DELETE", url + "?revision=2", json={}).status_code == 200
        assert client.get(url).status_code == 404
        assert client.post("/api/backups/restore", json={"name": backup["name"]}).status_code == 200
        assert client.get(url).json() == original


def test_pinned_topics_and_depth(client, monkeypatch):
    path = create(client)
    key = "general.brief.boundary"
    updated = deepcopy(bundled().data)
    next(q for q in updated["questions"] if q["id"] == key)["title"] = "Neue Formulierung?"
    lib = Library(updated)
    monkeypatch.setattr(routes, "bundled", lambda: lib)
    assert client.get(create(client)).json()["library"] == updated
    original = client.get(path).json()
    assert original["library"] == bundled().data
    scope = original["data"]["fields"]["scope"]
    scope["expanded"] = ["general.brief"]
    scope["overrides"] = {"general.brief": "standard"}
    result = save(
        client, path, 1, fields={"scope": scope}, answers={"project:" + key: answer("Grenze")}
    )
    assert key in result["active"] and result["done"] == 1
    scope["overrides"].clear()
    assert save(client, path, 2, fields={"scope": scope})["done"] == 0
    scope["depth"] = "standard"
    assert save(client, path, 3, fields={"scope": scope})["done"] == 1


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("general.brief.kind", ["bad"]),
        ("general.evidence.issues", 0),
        ("general.brief.contacts", [{"arbitrary": "x"}]),
        ("commercial.terms.deadline", "2025-02-29"),
        ("site.layout.area", -1),
        ("commercial.budget.budget", [20, 10]),
        ("lan.ports.strategy", "used"),
        ("general.evidence.evidence", "missing"),
        ("site.visit.permits", ["none", "escort"]),
        ("general.brief.goal", "  "),
    ],
)
def test_invalid_edit_is_atomic(client, key, value):
    path = create(client)
    response = client.patch(
        path,
        json={"revision": 1, "sites": {A: "Nord"}, "answers": {"project:" + key: answer(value)}},
    )
    assert response.status_code == 422
    assert client.get(path).json()["data"]["sites"] == {}


def test_no_cross_site_room_reference(client):
    key = room_question(client)
    path = create(client)
    save(
        client,
        path,
        1,
        sites={A: "Nord", B: "Süd"},
        objects={
            ROOM: dict(site=B, name="Raum", kind="room"),
            RACK: dict(site=A, name="R1", kind="rack"),
        },
    )
    response = client.patch(path, json={"revision": 2, "answers": {RACK + ":" + key: answer(ROOM)}})
    assert response.status_code == 422


def test_vendor_sides_and_template_agendas(client):
    for template in bundled().templates.values():
        path = create(client, template["id"])
        project = client.get(path).json()
        active = project["evaluation"]["active"]
        assert active[: len(template["agenda"])] == template["agenda"]
        assert not any(key.startswith("vendor.") for key in active)

    scope = project["data"]["fields"]["scope"]
    scope["overrides"]["vendor.c9800"] = "standard"
    scope["current"] = ["vendor.c9800"]
    active = save(client, path, 1, fields={"scope": scope})["active"]
    assert "vendor.c9800.tags" in active and "vendor.c9800.mode" not in active
    scope.update(current=[], target=["vendor.c9800"])
    active = save(client, path, 2, fields={"scope": scope})["active"]
    assert "vendor.c9800.mode" in active and "vendor.c9800.tags" not in active


def test_partial_range_and_document_status(client):
    path = create(client)
    field = "commercial.budget.budget"
    scope = {
        "depth": "compact",
        "topics": [],
        "include": [field, "general.evidence.evidence", "general.brief.goal"],
    }
    values = {
        "project:" + field: {"state": "unanswered", "value": [0, None]},
        "project:general.evidence.evidence": answer("outstanding"),
        "project:general.brief.goal": answer("outstanding"),
    }
    result = save(client, path, 1, fields={"scope": scope}, answers=values)
    assert result["done"] == 1
    assert client.get(path).json()["data"]["answers"]["project:" + field]["value"] == [0, None]
    assert save(client, path, 2, answers={"project:" + field: answer([0, 200])})["done"] == 2
