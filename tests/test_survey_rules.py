"""Assessment rules run on persisted projects, including inherited site values."""

import pytest

from netdeck.modules.survey.rules import matches
from test_assessment import RACK, A, B, answer, create, save


def scope(*questions):
    return {"topics": [], "depth": "compact", "include": list(questions)}


def rows(result, key):
    return [r for r in result["rows"] if r["id"] == key]


def entries(result, kind):
    return [e for e in result["entries"] if e["type"] == kind]


def test_scanner_actions_stay_local_with_consent_and_multiple_triggers(client):
    url = create(client)
    scanner = "wlan.clients.handheld_scanners"
    req = "wlan.roaming.requirements"
    ev = save(
        client,
        url,
        1,
        sites={A: "Lager", B: "Büro"},
        fields={"scope": scope(scanner, "site.layout.usage")},
        answers={
            "project:" + scanner: answer(False),
            A + ":" + scanner: answer(True),
            A + ":site.layout.usage": answer(["warehouse"]),
            A + ":wlan.roaming.moving": answer(True),
        },
    )
    (row,) = rows(ev, req)
    assert row["context"] == A and row["required"] and len(row["reasons"]) == 2
    assert not rows(ev, "wlan.handheld_details.stock")
    assert rows(ev, "wlan.handheld_details.datasheet")[0]["context"] == A
    (proposal,) = entries(ev, "activate_topic")
    task = next(e for e in entries(ev, "suggest_task") if "Scanner" in e["title"])
    assert task["context"] == "project"
    ev = save(client, url, 2, reviews={proposal["id"]: {"status": "accepted"}})
    (stock,) = rows(ev, "wlan.handheld_details.stock")
    assert stock["context"] == A
    ev = save(client, url, 3, answers={A + ":site.layout.usage": answer(["office"])})
    assert not rows(ev, "wlan.handheld_details.stock")
    assert len(rows(ev, req)[0]["reasons"]) == 1
    assert not client.get(url).json()["data"]["reviews"]


def test_chain_waits_for_confirmation_after_last_site_trigger_returns(client):
    url = create(client)
    mode = "wlan.deployment.mode"
    cloud = "management.cloud.internet"
    offline = "management.cloud.offline"
    ev = save(
        client,
        url,
        1,
        sites={A: "Nord", B: "Süd"},
        fields={"scope": scope(mode)},
        answers={"project:" + mode: answer(["meraki"]), "project:" + cloud: answer(False)},
    )
    assert len(rows(ev, "management.cloud.region")) == 1
    assert len(rows(ev, offline)) == 2
    ev = save(client, url, 2, answers={A + ":" + mode: answer(["c9800"])})
    assert [r["context"] for r in rows(ev, offline)] == [B]
    ev = save(client, url, 3, answers={A + ":" + mode: None})
    first, second = rows(ev, cloud)
    assert first["pending"] and not first["done"] and second["done"]
    assert [r["context"] for r in rows(ev, offline)] == [B]
    assert ev == client.get(url).json()["evaluation"]
    assert len(rows(save(client, url, 4, confirm=[A + ":" + cloud]), offline)) == 2


def test_evidence_conflict_and_review_fingerprint(client):
    url = create(client)
    mode = "management.platform.target"
    allowed = "project:management.cloud.allowed"
    ev = save(
        client,
        url,
        1,
        fields={"scope": scope(mode)},
        answers={"project:" + mode: answer(["cloud"]), allowed: {"state": "unknown"}},
    )
    assert not entries(ev, "raise_finding")
    ev = save(client, url, 2, answers={allowed: answer(False)})
    (finding,) = entries(ev, "raise_finding")
    assert finding["severity"] == "conflict" and finding["next"]
    key = finding["id"]
    res = client.patch(
        url, json={"revision": 3, "reviews": {key: {"status": "accepted", "reason": " "}}}
    )
    assert res.status_code == 422
    review = {key: {"status": "accepted", "reason": "Ausnahme beantragt"}}
    save(client, url, 3, reviews=review)
    save(client, url, 4, fields={"notes": "Intern"})
    assert client.get(url).json()["data"]["reviews"] == review
    ev = save(client, url, 5, answers={"project:" + mode: answer(["hybrid"])})
    assert entries(ev, "raise_finding")[0]["id"] != key
    assert not client.get(url).json()["data"]["reviews"]


def test_all_sites_needs_every_window_and_tasks_survive_trigger_removal(client):
    url = create(client)
    key = "ops.change.window"
    ev = save(
        client,
        url,
        1,
        sites={A: "Ost", B: "West"},
        fields={"scope": scope(key)},
        answers={A + ":" + key: answer(True), B + ":" + key: {"state": "unknown"}},
    )
    assert not any("Gemeinsames" in e["title"] for e in entries(ev, "suggest_task"))
    ev = save(client, url, 2, answers={B + ":" + key: answer(True)})
    task = next(e for e in entries(ev, "suggest_task") if "Gemeinsames" in e["title"])
    payload = dict(
        context=A,
        question=key,
        suggestion=task["id"],
        owner="customer",
        description="Termin klären",
        due="2027-01-01",
    )
    save(client, url, 3, tasks={RACK: payload})
    assert client.patch(url, json={"revision": 4, "tasks": {A: payload}}).status_code == 422
    save(client, url, 4, answers={B + ":" + key: answer(False)})
    data = client.get(url).json()["data"]
    assert data["tasks"][RACK]["description"] == "Termin klären"


def test_only_explicit_object_relations(client):
    url = create(client)
    sw, other, fiber, unused = (str(n) * 32 for n in range(4, 8))
    ev = save(
        client,
        url,
        1,
        sites={A: "Nord", B: "Süd"},
        fields={"scope": scope("lan.ports.mgig", "core.links.uploss")},
        objects={
            RACK: dict(site=A, kind="rack", name="R"),
            sw: dict(site=A, kind="switch", name="SW", rack=RACK, fibers=[fiber]),
            other: dict(site=A, kind="switch", name="SW2"),
            fiber: dict(site=A, kind="link", name="F"),
            unused: dict(site=A, kind="link", name="F2"),
        },
        answers={RACK + ":lan.ports.mgig": answer(True), sw + ":core.links.uploss": answer(True)},
    )
    assert [r["context"] for r in rows(ev, "core.links.load")] == [sw]
    assert [r["context"] for r in rows(ev, "passive.fiber.path")] == [fiber]
    assert [r["context"] for r in rows(ev, "core.continuity.scenarios")] == [A]
    bad = {B: dict(site=B, kind="switch", name="SW", rack=RACK)}
    assert client.patch(url, json={"revision": 2, "objects": bad}).status_code == 422

    for revision, details in enumerate([{"action": "remove"}, {"uplink": False}], 2):
        ev = save(
            client,
            url,
            revision,
            objects={fiber: dict(site=A, kind="link", name="F", details=details)},
        )
        assert not rows(ev, "passive.fiber.path")


@pytest.mark.parametrize("state", ["unknown", "na", "clarify", "unanswered"])
def test_empty_state_is_never_a_negative_comparison(state):
    assert not matches({"operator": "not_contains", "value": "walk"}, {"state": state})
    assert matches({"operator": state}, {"state": state})
    assert not matches({"operator": state}, None)


def test_all_catalog_triggers_and_non_value_states():
    """Exercise each bundled rule in its own context without unrelated activations."""
    from netdeck.modules.survey.library import bundled
    from netdeck.modules.survey.model import Fields
    from netdeck.modules.survey.rules import Evaluation

    lib = bundled()
    for rule in lib.data["rules"]:
        questions = [c["question"] for c in rule["conditions"]]
        objects = {}
        answers = {}
        for c in rule["conditions"]:
            q = lib.questions[c["question"]]
            ctx = {"project": "project", "site": A, "object": RACK}[q["scope"]]
            if ctx == RACK:
                objects[ctx] = dict(kind=q["object_type"], site=A)
            key = ctx + ":" + q["id"]
            op = c["operator"]
            spec = q["answer"]
            if op == "unknown":
                answers[key] = {"state": "unknown"}
            elif op == "outstanding":
                answers[key] = answer("outstanding")
            elif op == "contains":
                answers.setdefault(key, answer([]))["value"].append(c["value"])
            elif op == "not_contains":
                answers[key] = answer(
                    [next(v["id"] for v in spec["choices"] if v["id"] != c["value"])]
                )
            elif op == "answered":
                if spec["type"] == "document_request":
                    answers[key] = answer("available")
                elif spec["type"] == "table":
                    answers[key] = answer([{spec["columns"][0]["id"]: "Test"}])
                else:
                    answers[key] = answer([spec["choices"][0]["id"]])
            else:
                answers[key] = answer(c["value"] - 1 if op == "less_than" else c["value"])
        fields = Fields(
            customer="Test", name="Test", template="template.intro", scope=scope(*questions)
        )
        engine = Evaluation(lib, fields, {A: "A"}, objects, answers, set(), {})
        assert list(engine.triggers(rule)), rule["id"]
        for state in ("unanswered", "unknown", "na"):
            engine.answers = {k: {"state": state} for k in answers}
            expected = (all if rule["match"] == "all" else any)(
                c["operator"] == state for c in rule["conditions"]
            )
            assert bool(list(engine.triggers(rule))) == expected, rule["id"]


def test_unknown_certificate_prompts_evidence_and_no_conflict(client):
    url = create(client)
    ev = save(
        client,
        url,
        1,
        fields={"scope": scope("nac.strategy.target")},
        answers={
            "project:nac.strategy.target": answer(["tls"]),
            "project:nac.cert.pki": {"state": "unknown"},
        },
    )
    assert not entries(ev, "raise_finding")
    assert any(
        r["rule"] == "rule.nac.target_tls_nac.pki_unknown"
        for e in entries(ev, "suggest_task")
        for r in e["reasons"]
    )
    ev = save(client, url, 2, answers={"project:nac.cert.pki": answer(False)})
    assert entries(ev, "raise_finding")[0]["severity"] == "warning"


def test_suggested_depth_is_local_and_reversible(client):
    url = create(client)
    ev = save(
        client,
        url,
        1,
        sites={A: "Ost", B: "West"},
        fields={"scope": scope("ops.support.hours")},
        answers={A + ":ops.support.hours": answer("continuous")},
    )
    (proposal,) = entries(ev, "suggest_depth")
    assert proposal["context"] == A
    ev2 = save(
        client,
        url,
        2,
        reviews={proposal["id"]: {"status": "accepted"}},
        answers={A + ":ops.change.window": answer(False)},
    )
    extra = {r["id"] for r in ev2["rows"]} - {r["id"] for r in ev["rows"]}
    assert extra == {"ops.change.freeze", "ops.change.process", "ops.change.updates"}
    assert all([r["context"] for r in rows(ev2, k)] == ["project"] for k in extra)
    assert [r["context"] for r in rows(ev2, "ops.change.window")] == [A]
    assert entries(ev2, "raise_finding")[0]["severity"] == "warning"
    ev3 = save(client, url, 3, reviews={proposal["id"]: {"status": "open"}})
    assert extra.isdisjoint(ev3["active"])


def test_empty_conditions_require_an_active_open_answer():
    from netdeck.modules.survey.rules import matches

    for op in ("empty", "absent"):
        assert matches({"operator": op}, {})
        for a in (None, {"state": "unknown"}, {"state": "na"}, {"state": "clarify"}):
            assert not matches({"operator": op}, a)
