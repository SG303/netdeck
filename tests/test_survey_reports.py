"""Regression tests for frozen assessments and customer-safe exports."""

import io
import json

from openpyxl import load_workbook

from test_assessment import RACK, A, B, answer, create, save
from test_survey_photos import upload


def view(client, url, rev, version=0, generation=0):
    result = client.post(
        url + "/report", json=dict(revision=rev, generation=generation, version=version)
    )
    assert result.is_success, result.text
    return result.json()


def test_complete_lock_reopen_and_restore(client, cfg):
    url = create(client)
    key = "project:general.brief.goal"
    client.app.state.core.settings.set("mac.brand", {"company": "Original"})
    save(client, url, 1, answers={key: answer("Alpha")}, fields={"notes": "HIDDEN"})
    p = upload(client, url, 2).json()["photo"]
    save(client, url, 3, photos={A: dict(p, approved=True, caption="West", rotation=90)})
    draft = view(client, url, 4)
    assert draft["review"]["groups"] and draft["brand"]["company"] == "Original"
    assert client.patch(url, json=dict(revision=4, fields={"status": "closed"})).status_code == 422
    body = dict(revision=4, generation=0)
    assert client.post(url + "/complete", json=body).status_code == 422
    assert client.post(url + "/complete", json=dict(body, acknowledge=True)).json()["number"] == 1
    assert client.post(url + "/complete", json=dict(body, acknowledge=True)).status_code == 409
    one = view(client, url, 5, 1)
    assert one["photos"] == [dict(id=A, caption="West", rotation=90)]
    assert "Alpha" in str(one["public"]) and "HIDDEN" not in str(one)
    assert (
        client.patch(url, json={"revision": 5, "fields": {"notes": "Changed"}}).status_code == 409
    )
    assert upload(client, url, 5, B).status_code == 409
    assert (
        client.post(
            url + "/questions", json=dict(revision=5, generation=0, promote="test")
        ).status_code
        == 409
    )
    assert client.put("/api/brand", json=dict(company="Updated")).is_success
    assert client.get("/api/m/mac/brand").json()["company"] == "Updated"
    assert client.post(url + "/reopen", json=dict(body, revision=5)).is_success
    save(client, url, 6, answers={key: answer("Beta")}, photos={A: None})
    assert client.get(url + "/photos/" + A).status_code == 404
    assert client.get(url + "/photos/" + A + "?version=1").is_success
    assert (
        client.post(url + "/complete", json=dict(body, revision=7, acknowledge=True)).json()[
            "number"
        ]
        == 2
    )
    two = view(client, url, 8)
    assert "Beta" in str(two["public"]) and two["brand"]["company"] == "Updated"
    assert len(two["versions"]) == 2 and not two["photos"]
    backup = client.post("/api/backups", json={}).json()["name"]
    assert client.request("DELETE", url + "?revision=8", json={}).is_success
    assert not list(cfg.module_dir("survey").glob("*.jpg"))
    assert client.post("/api/backups/restore", json=dict(name=backup)).is_success
    assert client.post(url + "/reopen", json=dict(body, revision=8)).status_code == 409
    old = view(client, url, 8, 1, client.get(url + "?edit=true").json()["generation"])
    assert old["brand"] == one["brand"] and old["public"] == one["public"]
    assert client.get(url + "/photos/" + A + "?version=1").is_success


def book(client, url, revision, variant):
    res = client.post(url + "/excel/" + variant, json=dict(revision=revision, generation=0))
    assert res.is_success, res.text
    return load_workbook(io.BytesIO(res.content))


def contents(wb):
    return str([cell.value for sheet in wb for row in sheet for cell in row])


def test_customer_boundaries_and_request_sheets(client):
    url = create(client)
    task = dict(
        context="project",
        question="general.brief.goal",
        owner="customer",
        approved=True,
        description="SEND_ME",
        contact="PRIVATE_CONTACT",
        outcome="PRIVATE_RESULT",
    )
    save(
        client,
        url,
        1,
        fields=dict(
            notes="PRIVATE_NOTE",
            summary="BRIEF",
            scope=dict(
                depth="compact",
                topics=["general.brief", "general.business"],
                exclude=["commercial.terms.deadline"],
            ),
        ),
        answers={
            "project:general.brief.goal": dict(
                answer("=1+2"), comment="PRIVATE_COMMENT", priority="must"
            ),
            "project:general.business.day": dict(answer("PRIVATE_VALUE"), visibility="review"),
            "project:commercial.terms.deadline": answer("2029-11-12"),
        },
        tasks={
            A: task,
            B: dict(task, description="PRIVATE_TASK", owner="internal"),
            RACK: dict(task, description="PRIVATE_DRAFT", approved=False),
        },
    )
    data = view(client, url, 2)
    assert "PRIVATE" not in json.dumps(data["public"])
    wb = book(client, url, 2, "customer")
    assert len(wb.sheetnames) == 8
    assert "BRIEF" in contents(wb) and "SEND_ME" in contents(wb)
    assert "PRIVATE" not in contents(wb)
    assert wb["Anforderungen"]["F2"].value == "=1+2" and wb["Anforderungen"]["F2"].data_type == "s"
    internal = contents(book(client, url, 2, "internal"))
    for field in ("COMMENT", "NOTE", "CONTACT", "RESULT", "VALUE", "TASK", "DRAFT"):
        assert "PRIVATE_" + field in internal
    assert "2029-11-12" not in internal
    requests = contents(book(client, url, 2, "requests"))
    assert "SEND_ME" in requests and "PRIVATE" not in requests and "BRIEF" not in requests
    save(client, url, 2, tasks={A: dict(task, status="resolved")})
    assert "SEND_ME" not in contents(book(client, url, 3, "requests"))


def test_private_inputs_are_not_republished_by_calculations(client):
    url = create(client)
    save(
        client,
        url,
        1,
        sites={A: "Example"},
        objects={RACK: dict(kind="rack", site=A, name="R")},
        fields={"scope": {"depth": "compact", "topics": [], "include": ["lan.ports.manual"]}},
        answers={RACK + ":lan.ports.manual": dict(answer(6341), visibility="internal")},
    )
    assert "6341" not in contents(book(client, url, 2, "customer"))
    assert "6341" in contents(book(client, url, 2, "internal"))


def test_readiness_explains_conflict_after_all_questions_were_answered(client):
    url = create(client)
    evaluation = save(
        client,
        url,
        1,
        fields={"scope": {"depth": "compact", "topics": [], "include": ["general.brief.goal"]}},
        answers={"project:general.brief.goal": answer("Ziel")},
        sites={A: "Example"},
        objects={
            RACK: dict(
                kind="rack",
                site=A,
                name="R",
                details=dict(
                    budget=100,
                    poe_source="manual",
                    poe_demand=120,
                    corrections={"poe": {"value": 140, "reason": "PRIVATE_OVERRIDE"}},
                ),
            )
        },
    )
    data = view(client, url, 2)
    review = data["review"]
    assert review["done"] == review["total"] == 1
    energy = next(d for d in review["domains"] if d["title"].startswith("Energie"))
    assert energy["level"] == "Unzureichend"
    assert any("140 W" in item["text"] for item in energy["causes"])
    conflict = next(e for e in evaluation["entries"] if e["type"] == "raise_finding")
    save(client, url, 2, reviews={conflict["id"]: dict(status="accepted", reason="PRIVATE_RISK")})
    result = view(client, url, 3)
    assert result["review"]["risks"][0]["reason"] == "PRIVATE_RISK"
    assert "PRIVATE" not in str(result["public"])
    assert "PRIVATE" not in contents(book(client, url, 3, "customer"))
    internal = contents(book(client, url, 3, "internal"))
    assert "PRIVATE_OVERRIDE" in internal and "PRIVATE_RISK" in internal


def test_request_ownership_and_origin_after_completion(client):
    url = create(client)
    q = "general.brief.goal"
    task = dict(question=q, context="project", description="ONLY_IF_APPROVED", owner="internal")
    save(
        client,
        url,
        1,
        fields=dict(goals="GOALS", constraints="CONSTRAINTS", contacts="PRIVATE"),
        answers={
            "project:" + q: {"state": "unknown"},
            "project:general.business.day": dict(answer("INPUT"), origin="measured"),
        },
        tasks={A: task},
    )
    for rev, change in enumerate(
        [{}, dict(owner="customer"), dict(owner="customer", approved=True, status="resolved")], 2
    ):
        if rev > 2:
            save(client, url, rev - 1, tasks={A: dict(task, **change)})
        result = view(client, url, rev)
        assert "Woran merken" not in str(result["public"]["Pendenzen"])
        assert "ONLY_IF_APPROVED" not in contents(book(client, url, rev, "requests"))
        assert "Nicht in Kundenanfragen" in str(result["review"])
    save(client, url, 4, tasks={A: dict(task, owner="customer", approved=True)})
    assert "ONLY_IF_APPROVED" in contents(book(client, url, 5, "requests"))
    assert client.post(
        url + "/complete", json=dict(revision=5, generation=0, acknowledge=True)
    ).is_success
    internal = book(client, url, 6, "internal")
    assert any("INPUT" in row and "Messung" in row for row in internal["Alle Antworten"].values)
    public = contents(book(client, url, 6, "customer"))
    assert (
        "GOALS" in public
        and "CONSTRAINTS" in public
        and "PRIVATE" not in public
        and "Messung" not in public
    )


def test_inventory_actions_and_withheld_customer_tasks(client):
    from test_inventory import LINK, SW, item

    url = create(client)
    q = "general.brief.goal"
    task = dict(
        context="project",
        question=q,
        owner="customer",
        description="Hidden question",
        approved=True,
    )
    save(
        client,
        url,
        1,
        sites={A: "Site"},
        objects={SW: item("switch", action="remove"), LINK: item("link", action="remove")},
        tasks={
            A: task,
            B: dict(task, context=SW, question="", description="Draft", approved=False),
        },
        answers={"project:" + q: dict(visibility="internal", state="unknown")},
    )
    report = view(client, url, 2)
    gaps = report["review"]["groups"]["Nicht in Kundenanfragen"]
    assert len(gaps) == 2
    assert "Frage" in str(gaps) and "Freigabe" in str(gaps)
    customer = book(client, url, 2, "customer")
    assert "Hidden question" not in contents(customer) and "Draft" not in contents(customer)
    for name in ("Geräte", "Verkabelung"):
        assert list(customer[name].values)[1][-1] == "Entfernen"
