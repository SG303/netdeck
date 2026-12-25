"""Personal definitions, simulation and preservation of pinned project data."""

from contextlib import contextmanager
from copy import deepcopy
from unittest.mock import Mock

from netdeck.modules.survey import routes
from netdeck.modules.survey.library import Library, bundled
from test_assessment import answer, create, save

URL = "/api/m/survey/library"


def draft(client):
    record = client.get(URL).json()
    return {key: record[key] for key in ("revision", "generation", "personal")}


def question(name="custom"):
    return dict(
        bundled().questions["general.brief.reason"],
        id="personal.questions." + name,
        title="Eigene Frage " + name + "?",
        answer={"type": "boolean", "allow_unknown": True},
    )


def test_personal_roundtrip_reset_and_updates(client, monkeypatch):
    key = "general.brief.reason"
    first = create(client)
    old = client.get(first).json()
    body = draft(client)
    custom = dict(bundled().questions[key], title="Warum möchten Sie wechseln?")
    body["personal"]["questions"] = [custom]
    assert client.put(URL, json=body).is_success
    assert client.put(URL, json=body).status_code == 409
    second = create(client)
    updated = deepcopy(bundled().data)
    next(q for q in updated["questions"] if q["id"] == key)["title"] = "Was hat sich geändert?"
    monkeypatch.setattr(routes, "bundled", lambda: Library(updated))
    assert client.get(URL).json()["updates"] == {key: "changed"}
    assert client.put(URL + "/seen?generation=0", json={}).is_success
    assert not client.get(URL).json()["updates"]
    exported = client.get(URL + "/export").json()
    assert exported["questions"] == [custom]
    assert client.get(first).json() == old

    def title(path):
        return next(
            q["title"] for q in client.get(path).json()["library"]["questions"] if q["id"] == key
        )

    assert title(create(client)) == custom["title"]
    assert client.put(URL, json=dict(draft(client), personal={"format_version": "1.2"})).is_success
    assert title(create(client)) == "Was hat sich geändert?"
    assert title(second) == custom["title"]
    assert client.put(URL, json=dict(draft(client), personal=exported)).is_success
    assert client.get(URL + "/export").json() == exported


def test_simulate_and_validate_without_mutating_catalog(client):
    body = draft(client)
    before = deepcopy(body)
    q = question()
    follow = dict(question("follow"), activation="conditional")
    rule = dict(
        id="personal.rules.scanner",
        name="Folgefrage",
        version=1,
        scope="project",
        match="all",
        aggregation="local",
        conditions=[dict(question=q["id"], operator="equals", value=True)],
        actions=[dict(type="activate_question", target=follow["id"])],
    )
    template = deepcopy(bundled().templates["template.intro"])
    template.update(id="personal.templates.scanner", agenda=[q["id"]])
    body["personal"].update(questions=[q, follow], rules=[rule], templates=[template])
    result = client.post(
        URL + "/preview",
        json=dict(body, template=template["id"], answers={"project:" + q["id"]: answer(True)}),
    )
    assert result.is_success, result.text
    assert any(r["id"] == follow["id"] and r["reasons"] for r in result.json()["rows"])
    assert draft(client) == before
    rule["conditions"][0]["question"] = follow["id"]
    assert client.put(URL, json=body).status_code == 422
    rule["conditions"][0]["question"] = "missing"
    assert client.put(URL, json=body).status_code == 422
    assert draft(client) == before
    rule["conditions"][0]["question"] = q["id"]
    assert client.put(URL, json=body).is_success
    assert client.get("/api/m/survey/templates").json()[-1]["id"] == template["id"]


def test_preview_can_try_out_topic_consent_without_changing_the_library(client):
    before = draft(client)
    focus = ["wlan.clients.handheld_scanners", "site.layout.usage"]
    body = dict(before, template="template.intro", focus=focus)

    def simulate():
        response = client.post(URL + "/preview", json=body)
        assert response.is_success, response.text
        return response.json()

    keys = {r["id"]: r["context"] + ":" + r["id"] for r in simulate()["rows"]}
    body["answers"] = {keys[focus[0]]: answer(True), keys[focus[1]]: answer(["warehouse"])}
    result = simulate()
    assert not any(r["id"] == "wlan.handheld_details.stock" for r in result["rows"])
    proposal = next(e for e in result["entries"] if e["type"] == "activate_topic")
    body["accepted"] = [proposal["id"]]
    assert any(r["id"] == "wlan.handheld_details.stock" for r in simulate()["rows"])
    assert draft(client) == before


def test_project_question_and_promotion_only_copy_definition(client):
    one, two = create(client), create(client)
    q = question()
    url = one + "/questions"
    assert client.post(url, json=dict(generation=0, revision=1, question=q)).is_success
    assert q["id"] in client.get(one).json()["evaluation"]["active"]
    assert q["id"] not in client.get(two).text
    assert q["id"] not in client.get(URL + "/export").text
    save(
        client,
        one,
        2,
        fields={"notes": "PRIVATE"},
        answers={"project:" + q["id"]: dict(answer(True), comment="PRIVATE")},
    )
    assert client.post(url, json=dict(generation=0, revision=3, promote=q["id"])).is_success
    exported = client.get(URL + "/export")
    assert exported.json()["questions"] == [q]
    assert "PRIVATE" not in exported.text and "Demo" not in exported.text
    assert q["id"] in client.get(create(client)).text
    for bad in (
        {"notes": "PRIVATE"},
        {"questions": [dict(q, comment="PRIVATE")]},
        {"format_version": "3"},
    ):
        body = draft(client)
        body["personal"].update(bad)
        assert client.put(URL, json=body).status_code == 422
    assert exported.json() == client.get(URL + "/export").json()


def test_reuse_is_independent_and_needs_confirmation(client):
    from test_assessment import RACK, A, B
    from test_survey_photos import upload

    source = create(client)
    key = RACK + ":lan.ports.manual"
    driver = RACK + ":lan.ports.strategy"
    save(
        client,
        source,
        1,
        fields={"goals": "Goal", "notes": "SECRET", "contacts": "SECRET"},
        sites={A: "North", B: "South"},
        objects={
            RACK: dict(
                kind="rack", name="West", site=A, details={"notes": "SECRET", "capacity": 24}
            )
        },
        answers={driver: answer("manual"), key: dict(answer(40), comment="SECRET")},
        tasks={A: dict(context=RACK, question="", description="SECRET")},
    )
    photo = upload(client, source, 2, target="object:" + RACK).json()["photo"]
    save(client, source, 3, photos={A: dict(photo, approved=True, caption="Demo")})
    before = client.get(source).json()
    payload = dict(
        name="Copy",
        customer="Other",
        template="template.intro",
        reuse=dict(
            source=int(source.rsplit("/", 1)[1]),
            generation=0,
            revision=4,
            fields=["goals"],
            sites=[A],
            objects=[RACK],
            answers=[driver, key],
            photos=[A],
        ),
    )
    path = "/api/m/survey/projects"
    created = client.post(path, json=payload)
    assert created.status_code == 201, created.text
    copy = path + "/" + str(created.json()["id"])
    pending = client.get(copy).json()
    assert pending["data"]["fields"]["review_import"]
    assert "SECRET" not in str(pending)
    assert not pending["evaluation"]["sizing"]["racks"]
    assert pending["data"]["sites"] == {A: "North"}
    assert pending["data"]["fields"]["goals"] == "Goal"
    assert not pending["data"]["photos"][A]["approved"]
    assert client.get(copy + "/photos/" + A).content == client.get(source + "/photos/" + A).content
    assert client.patch(copy, json={"revision": 1, "fields": {"notes": "test"}}).status_code == 409
    ev = save(client, copy, 1, fields={"review_import": False})
    assert ev["sizing"]["racks"][RACK]["metrics"][0]["needed"] is None
    assert not any(r["id"] == "lan.ports.manual" for r in ev["rows"])
    ev = save(client, copy, 2, confirm=[driver])
    assert any(r["pending"] and r["id"] == "lan.ports.manual" for r in ev["rows"])
    ev = save(client, copy, 3, confirm=[key])
    assert ev["sizing"]["racks"][RACK]["metrics"][0]["needed"] == 48
    save(client, copy, 4, photos={A: None}, answers={key: answer(20)})
    assert client.get(source).json() == before
    payload["reuse"]["sites"] = []
    assert client.post(path, json=payload).status_code == 422
    payload["reuse"]["revision"] = 2
    assert client.post(path, json=payload).status_code == 409
    assert len(client.get(path).json()) == 2


def test_reused_shared_answer_stays_pending_for_new_sites(client):
    from test_assessment import A, B

    source = create(client)
    key = "project:general.evidence.issues"
    save(client, source, 1, answers={key: answer(True)})
    response = client.post(
        "/api/m/survey/projects",
        json=dict(
            name="Copy",
            customer="Demo",
            template="template.intro",
            reuse=dict(source=int(source.split("/")[-1]), revision=2, generation=0, answers=[key]),
        ),
    )
    copy = "/api/m/survey/projects/" + str(response.json()["id"])
    save(client, copy, 1, fields={"review_import": False})
    ev = save(client, copy, 2, sites={A: "Site A", B: "Site B"})

    def rows(ev, group):
        return [row for row in ev[group] if row["id"] == "general.evidence.issues"]

    assert len(rows(ev, "rows")) == 2
    assert all(r["pending"] for r in rows(ev, "rows"))
    assert rows(ev, "shared")[0]["pending"]
    ev = save(client, copy, 3, confirm=[key])
    assert all(r["done"] for r in rows(ev, "rows"))


def test_all_bundled_formats_are_lossless_in_the_editor():
    from netdeck.modules.survey.personal import SECTIONS, Personal, combine

    library = bundled()
    raw = {key: library.data[key] for key in SECTIONS}
    doc = Personal(format_version="1.2", **raw).model_dump(exclude_none=True)
    assert combine(library, doc).data == library.data


def test_reuse_confirmation_belongs_to_the_fact(client):
    from test_assessment import BASE, A, B
    from test_survey_reports import view

    src = create(client)
    q = "general.business.process"
    default, local = "project:" + q, A + ":" + q
    save(
        client,
        src,
        1,
        sites={A: "A"},
        answers={default: answer("Unconfirmed"), local: answer("Override")},
    )

    def copy(keys):
        reuse = dict(
            source=int(src.split("/")[-1]), revision=2, generation=0, answers=keys, sites=[A]
        )
        res = client.post(
            BASE, json=dict(customer="Demo", name="Test", template="template.intro", reuse=reuse)
        )
        url = BASE + "/" + str(res.json()["id"])
        save(client, url, 1, fields={"review_import": False})
        return url

    url = copy([default])
    inherited = client.get(url).json()["data"]["answers"][default]
    ev = save(
        client, url, 2, answers={local: dict(inherited, comment="Note", visibility="customer")}
    )
    assert next(r for r in ev["rows"] if r["id"] == q)["pending"]
    assert "Unconfirmed" not in str(view(client, url, 3)["public"])
    url = copy([default, local])
    save(client, url, 2, confirm=[local])
    ev = save(client, url, 3, sites={B: "B"}, answers={local: None})
    assert [r["pending"] for r in ev["rows"] if r["id"] == q] == [True, True]
    ev = save(client, url, 4, confirm=[default])
    assert all(r["done"] for r in ev["rows"] if r["id"] == q)


def test_update_rebases_saved_overrides_without_reusing_retired_ids(client, monkeypatch):
    body = draft(client)
    base = deepcopy(bundled().data)
    key = "guide.lan.ports.bundle"
    note = next(n for n in base["knowledge"] if n["id"] == key)
    q = next(q for q in base["questions"] if q["id"] == "core.topology.layers")
    body["personal"].update(
        knowledge=[dict(note, text="Saved note")], questions=[dict(q, title="Custom title?")]
    )
    assert client.put(URL, json=body).is_success
    old = create(client)
    base["knowledge"].remove(note)
    for question in base["questions"]:
        if key in question["knowledge"]:
            question["knowledge"].remove(key)
    base["metadata"]["retired_ids"].append(key)
    q["answer"]["choices"].append(dict(id="new_choice", label="New"))
    rule = deepcopy(next(r for r in base["rules"] if r["id"] == "rule.core.layers_fabric"))
    rule["id"] = "rule.core.layers_new"
    rule["conditions"][0]["value"] = "new_choice"
    base["rules"].append(rule)
    updated = Library(base)
    monkeypatch.setattr(routes, "bundled", lambda: updated)
    assert client.get(URL).json()["updates"][key] == "removed"
    assert client.get("/api/m/survey/templates").is_success
    lib = client.get(create(client)).json()["library"]
    assert any(
        n["id"].startswith("personal.knowledge.") and n["text"] == "Saved note"
        for n in lib["knowledge"]
    )
    assert next(x for x in lib["questions"] if x["id"] == q["id"])["title"] == "Custom title?"
    saved_note = next(n for n in lib["knowledge"] if n["text"] == "Saved note")
    assert any(saved_note["id"] in q["knowledge"] for q in lib["questions"])
    assert client.put(URL, json=draft(client)).is_success
    assert any(n["id"] == key for n in client.get(old).json()["library"]["knowledge"])


def test_library_cache_reuses_saved_definitions_but_not_restored_revision(client, monkeypatch):
    body = draft(client)
    backup = client.post("/api/backups", json={}).json()["name"]
    body["personal"]["questions"] = [question("before")]
    assert client.put(URL, json=body).is_success
    combine = Mock(wraps=routes.personal.combine)
    monkeypatch.setattr(routes.personal, "combine", combine)
    assert client.get("/api/m/survey/templates").is_success
    assert client.get(URL).is_success
    url = create(client)
    assert combine.call_count == 1
    db = client.app.state.core.db
    first = routes.read_project(db, int(url.split("/")[-1]))[1]
    assert "personal.questions.before" in first.questions
    assert client.post("/api/backups/restore", json={"name": backup}).is_success
    body = draft(client)
    body["personal"]["questions"] = [question("after")]
    assert client.put(URL, json=body).is_success
    new = create(client)
    library = routes.read_project(db, int(new.split("/")[-1]))[1]
    assert "personal.questions.after" in library.questions
    assert "personal.questions.before" not in library.questions


def test_warm_project_reads_skip_library_content_and_writer_lock(client, monkeypatch):
    url = create(client)
    assert client.get(url).is_success
    db = client.app.state.core.db
    original = db.read
    queries = []

    @contextmanager
    def trace():
        with original() as conn:
            conn.set_trace_callback(queries.append)
            yield conn

    exclusive = Mock(wraps=db.exclusive)
    monkeypatch.setattr(db, "read", trace)
    monkeypatch.setattr(db, "exclusive", exclusive)
    assert client.get(url).is_success
    exclusive.assert_not_called()
    save(client, url, 1, fields={"notes": "changed"})
    assert queries and not any("survey_libraries" in sql for sql in queries)


def test_update_drops_only_invalid_references_from_personal_entries(client, monkeypatch):
    body = draft(client)
    base = deepcopy(bundled().data)
    qs = {q["id"]: q for q in base["questions"]}
    gone, moved, table = "general.evidence.sensitive", "site.visit.photo", "nac.strategy.matrix"
    template = deepcopy(bundled().templates["template.visit"])
    template["topics"].append("general.evidence")
    template["depth_overrides"]["general.evidence"] = "standard"
    template.update(
        id="personal.templates.own", name="Own", agenda=["general.brief.reason", gone, moved]
    )

    def rule(name, match, *conditions):
        return dict(
            id="personal.rules." + name,
            name=name,
            version=1,
            scope="project",
            match=match,
            aggregation="local",
            conditions=list(conditions),
            actions=[dict(type="suggest_task", title=name, requires_acceptance=True)],
        )

    keep = dict(question="general.brief.kind", operator="clarify")
    stale = dict(question="general.brief.kind", operator="contains", value="new")
    lost = dict(question=gone, operator="unknown")
    body["personal"].update(
        templates=[template],
        questions=[dict(qs[table], title="Eigene Matrix?"), dict(qs[gone], title="Eigenes?")],
        rules=[
            rule("any", "any", keep, dict(stale, operator="not_contains")),
            rule("all", "all", keep, stale),
            rule("own", "all", lost),
        ],
    )
    assert client.put(URL, json=body).is_success

    # A release retires a question, moves another to a later phase, drops a choice, adds a column.
    base["questions"].remove(qs[gone])
    base["metadata"]["retired_ids"].append(gone)
    qs[moved]["phase"] = "technical"
    qs[table]["answer"]["columns"].append(dict(id="extra", label="Extra", type="short_text"))
    kind = qs["general.brief.kind"]["answer"]
    kind["choices"] = [c for c in kind["choices"] if c["id"] != "new"]
    base["rules"] = [
        r for r in base["rules"] if not any(c.get("value") == "new" for c in r["conditions"])
    ]
    for t in base["templates"]:
        t["agenda"] = [k for k in t["agenda"] if k not in (gone, moved)]
    activated = {a.get("target") for r in base["rules"] for a in r["actions"]}
    for q in base["questions"]:
        if q["id"] not in activated:
            q.pop("activation", None)
    updated = Library(base)
    monkeypatch.setattr(routes, "bundled", lambda: updated)
    result = client.get(URL).json()
    assert not result["issue"]
    personal = result["personal"]
    copy = next(q["id"] for q in personal["questions"] if q["title"] == "Eigenes?")
    assert copy.startswith("personal.questions.")
    assert personal["templates"][0]["agenda"] == ["general.brief.reason", copy]
    assert {r["name"]: len(r["conditions"]) for r in personal["rules"]} == {"any": 1, "own": 1}
    matrix = next(q for q in personal["questions"] if q["id"] == table)
    assert matrix["answer"]["columns"][-1]["id"] == "extra"
    assert create(client)
    assert client.put(URL, json=draft(client)).is_success


def test_reuse_accepts_a_shortened_table_when_the_used_columns_remain(client, monkeypatch):
    source = create(client)
    key = "project:general.brief.contacts"
    save(client, source, 1, answers={key: answer([{"field_1": "Leitung"}])})
    updated = deepcopy(bundled().data)
    columns = next(q for q in updated["questions"] if key.endswith(q["id"]))["answer"]["columns"]
    columns.pop()
    library = Library(updated)
    monkeypatch.setattr(routes, "bundled", lambda: library)

    def reuse(revision):
        pick = dict(source=int(source.split("/")[-1]), generation=0, revision=revision)
        body = dict(name="Copy", customer="Demo", template="template.intro")
        return client.post(
            "/api/m/survey/projects", json=dict(body, reuse=dict(pick, answers=[key]))
        ).status_code

    assert reuse(2) == 201
    save(client, source, 2, answers={key: answer([{"field_1": "Leitung", "field_3": "Ja"}])})
    assert reuse(3) == 422
