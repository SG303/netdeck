"""Desk tasks (issue #25, stage 2): parser, index, patches, task notes, Tasks view."""

from __future__ import annotations

from datetime import date

import pytest

from netdeck.modules.desk import board, store, tasks

URL = "/api/m/desk/entries"


def create(http, **fields):
    response = http.post(URL, json=fields)
    assert response.status_code == 201, response.text
    return response.json()


def view(http, **params):
    return http.get("/api/m/desk/tasks", params=params).json()


def found(body):
    return [(t.line, t.text, t.done, t.starred, t.phase, t.ref) for t in tasks.parse(body)]


def test_parser_follows_the_checkbox_grammar():
    body = "\n".join(
        [
            "- [ ] Vor der ersten Überschrift",  # 0
            "# Planung",  # 1
            "- [x] Erledigt",  # 2
            "* [X] Stern-Marker",  # 3
            "+ [ ] Plus-Marker ⭐",  # 4
            "1. [ ] Nummer ⭐\ufe0f",  # 5
            "2) [ ] Klammer",  # 6
            "    - [ ] Verschachtelt",  # 7
            "\t- [ ] Mit Tab",  # 8
            "-  [ ] zwei Leerzeichen",  # 9
            "- [ ]ohne Leerzeichen",  # 10
            "- [ ]   ",  # 11
            "> - [ ] im Zitat",  # 12
            "<!-- - [ ] HTML -->",  # 13
            "Absatz",  # 14
            "    - [ ] eingerückter Code",  # 15
            "```text",  # 16
            "- [ ] im Code",  # 17
            "## kein Wechsel",  # 18
            "```",  # 19
            "~~~",  # 20
            "- [ ] Tilde",  # 21
            "~~~",  # 22
            "## Umstellung ##",  # 23
            "- [ ] Nach Code",  # 24
            "#Kein Titel",  # 25
            "- [Freigabe \\[A\\]](desk:3f0c2a44-5a0e-4d0c-9d5e-0a1b2c3d4e5f)",  # 26
            "- Text [Link](desk:3f0c2a44-5a0e-4d0c-9d5e-0a1b2c3d4e5f)",  # 27
        ]
    )
    ref = "3f0c2a44-5a0e-4d0c-9d5e-0a1b2c3d4e5f"
    assert found(body) == [
        (0, "Vor der ersten Überschrift", False, False, "Allgemein", None),
        (2, "Erledigt", True, False, "Planung", None),
        (3, "Stern-Marker", True, False, "Planung", None),
        (4, "Plus-Marker", False, True, "Planung", None),
        (5, "Nummer", False, True, "Planung", None),
        (6, "Klammer", False, False, "Planung", None),
        (7, "Verschachtelt", False, False, "Planung", None),
        (8, "Mit Tab", False, False, "Planung", None),
        (24, "Nach Code", False, False, "Umstellung", None),
        (26, "Freigabe [A]", False, False, "Umstellung", ref),
    ]


def test_star_and_toggle_change_exactly_one_suffix():
    assert tasks.toggled("  - [ ] Text [ ] bleibt") == "  - [x] Text [ ] bleibt"
    assert tasks.toggled("1. [X] Text") == "1. [ ] Text"
    assert tasks.starred("- [ ] Text") == "- [ ] Text ⭐"
    assert tasks.starred("- [ ] Text ⭐") == "- [ ] Text"
    assert tasks.starred("- [ ] Text ⭐\ufe0f") == "- [ ] Text"
    assert tasks.reference_line("  3. [x] Rack [A] ⭐", "id", "Rack [A]") == (
        "  3. [Rack \\[A\\]](desk:id)"
    )


@pytest.mark.parametrize(
    ("body", "heading", "expected"),
    [
        # After the last task and its nested lines, with its indentation and marker.
        (
            "## A\n- [ ] eins\n  - [ ] unter\n  mehr\n\n## B",
            0,
            "## A\n- [ ] eins\n  - [ ] unter\n  mehr\n- [ ] neu\n\n## B",
        ),
        ("## A\n3. [ ] drei\n## B", 0, "## A\n3. [ ] drei\n4. [ ] neu\n## B"),
        # A phase without tasks: after its last non-empty line.
        ("## A\nText\n\n## B\n- [ ] x", 0, "## A\nText\n- [ ] neu\n\n## B\n- [ ] x"),
        ("## A", 0, "## A\n- [ ] neu"),
        # "Allgemein": before the first heading.
        ("Intro\n\n## A\n- [ ] x", -1, "Intro\n- [ ] neu\n\n## A\n- [ ] x"),
        ("", -1, "- [ ] neu\n"),
    ],
)
def test_plus_task_inserts_at_the_end_of_the_phase(client, body, heading, expected):
    note = create(client, title="Phasen", body=body)
    lines = body.split("\n")
    response = client.post(
        f"{URL}/{note['id']}/add",
        json={
            "heading": heading,
            "expected": lines[heading] if heading >= 0 else "",
            "text": "neu",
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["body"] == expected
    assert response.json()["revision"] == 2


def test_plus_task_checks_the_heading(client):
    note = create(client, title="Phasen", body="## A\n- [ ] x")
    stale = client.post(
        f"{URL}/{note['id']}/add", json={"heading": 0, "expected": "## B", "text": "y"}
    )
    assert stale.status_code == 409
    empty = client.post(
        f"{URL}/{note['id']}/add", json={"heading": 0, "expected": "## A", "text": " "}
    )
    assert empty.status_code == 422


def test_index_is_rebuilt_with_every_body_change(client):
    note = create(client, title="Index", body="# A\r\n- [ ] eins\r\n- [x] zwei")
    db = client.app.state.core.db
    rows = db.query("SELECT line, text, done, phase FROM desk_tasks WHERE entry=?", (note["id"],))
    assert [tuple(r) for r in rows] == [(1, "eins", 0, "A"), (2, "zwei", 1, "A")]
    fields = {k: note[k] for k in store.COLUMNS} | {"body": "- [ ] neu"}
    client.put(f"{URL}/{note['id']}", json={"revision": 1, **fields})
    rows = db.query("SELECT line, text, phase FROM desk_tasks WHERE entry=?", (note["id"],))
    assert [tuple(r) for r in rows] == [(0, "neu", "Allgemein")]
    # The migration hook rebuilds a missing index.
    with db.write() as conn:
        conn.execute("DELETE FROM desk_tasks")
        store.index_all(conn)
    assert db.query_one("SELECT count(*) FROM desk_tasks")[0] == 1


def test_line_patches_change_one_line_or_refuse(client):
    body = "# A\n- [ ] eins\n- [ ] zwei\n```\n- [ ] code\n```"
    note = create(client, title="Patch", body=body)
    url = f"{URL}/{note['id']}/lines"
    done = client.post(url, json={"line": 2, "expected": "- [ ] zwei", "op": "toggle"}).json()
    assert done["body"] == body.replace("- [ ] zwei", "- [x] zwei") and done["revision"] == 2
    star = client.post(url, json={"line": 1, "expected": "- [ ] eins", "op": "star"}).json()
    assert star["body"].split("\n")[1] == "- [ ] eins ⭐"
    stale = client.post(url, json={"line": 1, "expected": "- [ ] eins", "op": "toggle"})
    assert stale.status_code == 409
    assert stale.json()["detail"] == "Notiz wurde geändert. Bitte neu laden."
    code = client.post(url, json={"line": 4, "expected": "- [ ] code", "op": "toggle"})
    assert code.status_code == 422
    assert client.post(url, json={"line": 99, "expected": "", "op": "toggle"}).status_code == 409


def test_task_notes_waiting_and_follow_up(client):
    task = create(client, kind="task", title="Lieferfrist anfragen", customer="Beispiel AG")
    assert (task["kind"], task["status"], task["starred"]) == ("task", "open", False)
    fields = {k: task[k] for k in store.COLUMNS}
    waiting = client.put(
        f"{URL}/{task['id']}",
        json={
            **fields,
            "revision": 1,
            "status": "waiting",
            "follow_up": "2026-12-22",
            "starred": True,
        },
    ).json()
    assert (waiting["status"], waiting["follow_up"], waiting["starred"]) == (
        "waiting",
        "2026-12-22",
        True,
    )
    # A follow-up only belongs to waiting task notes; a note never has a star.
    reopened = client.put(
        f"{URL}/{task['id']}", json={**fields, "revision": 2, "follow_up": "2026-12-22"}
    ).json()
    assert reopened["follow_up"] is None
    note = create(client, title="Notiz", starred=True, follow_up="2026-12-22", status="active")
    assert note["starred"] is False and note["follow_up"] is None

    url = f"{URL}/{task['id']}/task"
    checked = client.patch(url, json={"revision": 3, "done": True}).json()
    assert checked["status"] == "done" and checked["revision"] == 4
    assert client.patch(url, json={"revision": 3, "starred": False}).status_code == 409
    assert client.patch(f"{URL}/{note['id']}/task", json={"revision": 1}).status_code == 422


def test_promotion_is_one_step_and_atomic(client):
    body = "# Umstellung\n  - [x] Uplink [A] prüfen ⭐\n- [ ] Rest"
    note = create(client, title="Core", customer="Beispiel AG", ticket="CHA-1234", body=body)
    url = f"{URL}/{note['id']}/promote"
    result = client.post(url, json={"line": 1, "expected": "  - [x] Uplink [A] prüfen ⭐"}).json()
    task, updated = result["task"], result["note"]
    assert (task["title"], task["status"], task["starred"]) == ("Uplink [A] prüfen", "done", True)
    assert (task["customer"], task["ticket"]) == ("Beispiel AG", "CHA-1234")
    assert updated["body"].split("\n")[1] == f"  - [Uplink \\[A\\] prüfen](desk:{task['id']})"
    assert updated["revision"] == 2

    before = client.app.state.core.db.query_one("SELECT count(*) FROM desk_entries")[0]
    stale = client.post(url, json={"line": 1, "expected": "  - [x] Uplink [A] prüfen ⭐"})
    assert stale.status_code == 409
    assert client.post(url, json={"line": 0, "expected": "# Umstellung"}).status_code == 422
    assert client.app.state.core.db.query_one("SELECT count(*) FROM desk_entries")[0] == before


def test_tasks_view_places_each_task_note_once_and_counts_progress(client):
    task = create(client, kind="task", title="Freigabe", status="waiting")
    ref = f"- [Freigabe](desk:{task['id']})"
    project = create(
        client,
        title="Core-Wechsel",
        project=True,
        body=f"# Planung\n- [x] a\n- [ ] b\n# Umstellung\n{ref}\n{ref}\n- [Weg](desk:{'0' * 8}-0000-0000-0000-000000000000)",
    )
    later = create(client, title="Später", body=f"{ref}\n- [ ] eigene")
    closed = create(client, title="Zu", status="closed", body="- [ ] versteckt")
    alone = create(client, kind="task", title="Allein", body="- [ ] Teilschritt")

    data = view(client)
    rows = [(r["kind"], r["entry"], r.get("task"), r.get("text")) for r in data["rows"]]
    assert rows.count(("task", project["id"], task["id"], None)) == 1
    assert ("task", later["id"], task["id"], None) not in rows
    assert ("line", later["id"], None, "eigene") in rows
    assert all(r["entry"] != closed["id"] for r in data["rows"])
    assert ("task", alone["id"], alone["id"], None) in rows
    assert ("line", alone["id"], None, "Teilschritt") in rows
    host = next(e for e in data["entries"] if e["id"] == project["id"])
    assert [(h["line"], h["raw"], h["name"]) for h in host["headings"]] == [
        (0, "# Planung", "Planung"),
        (3, "# Umstellung", "Umstellung"),
    ]
    line = next(r for r in data["rows"] if r.get("text") == "b")
    assert line["raw"] == "- [ ] b" and line["phase"] == "Planung"

    progress = data["progress"][project["id"]]
    assert progress == {
        "phases": [
            {"name": "Planung", "done": 1, "total": 2},
            {"name": "Umstellung", "done": 0, "total": 1},
        ],
        "done": 1,
        "total": 3,
        "related": 0,
    }
    client.patch(f"{URL}/{task['id']}/task", json={"revision": task["revision"], "done": True})
    assert view(client)["progress"][project["id"]]["done"] == 2
    assert any(r["entry"] == closed["id"] for r in view(client, closed=True)["rows"])


def test_progress_counts_open_tasks_outside_the_project_note(client):
    project = create(client, title="Wechsel", project=True, body="- [x] a")
    pid = project["id"]
    create(client, title="Abnahme", in_project=pid, body="- [ ] messen\n- [x] fertig")
    create(client, title="Zu", in_project=pid, status="closed", body="- [ ] versteckt")
    # A task note with an open step, placed in a note outside of the project.
    task = create(client, kind="task", title="Freigabe", in_project=pid, body="- [ ] Schritt")
    create(client, title="Anruf", body=f"- [Freigabe](desk:{task['id']})\n- [ ] fremd")
    # The project's own references belong to the plan.
    own = create(client, kind="task", title="Eigene", in_project=pid)
    body = f"- [x] a\n- [Eigene](desk:{own['id']})"
    data = {"title": "Wechsel", "status": "active", "project": True, "body": body, "revision": 1}
    assert client.put(f"{URL}/{pid}", json=data).status_code == 200

    progress = view(client)["progress"][pid]
    assert (progress["done"], progress["total"], progress["related"]) == (1, 2, 3)
    dashboard = client.get("/api/m/desk/dashboard").json()["projects"][0]
    assert dashboard["related"] == 3
    done = {"revision": task["revision"], "done": True}
    client.patch(f"{URL}/{task['id']}/task", json=done)
    assert view(client)["progress"][pid]["related"] == 2


@pytest.mark.parametrize(
    ("line", "text", "due", "star"),
    [
        ("- [ ] Offerte ⏳ 2026-12-29", "Offerte", "2026-12-29", False),
        ("- [ ] Offerte ⏳ 2026-12-29 ⭐", "Offerte", "2026-12-29", True),
        ("- [ ] Offerte ⭐ ⏳\ufe0f 2026-12-29  ", "Offerte", "2026-12-29", True),
        ("- [ ] Offerte ⏳ 2026-02-31", "Offerte ⏳ 2026-02-31", None, False),
        ("- [ ] Ab ⏳ 2026-12-29 prüfen", "Ab ⏳ 2026-12-29 prüfen", None, False),
        ("- [ ] ⏳ 2026-12-29", "⏳ 2026-12-29", None, False),
    ],
)
def test_date_suffix(line, text, due, star):
    parsed = tasks.parse(line)[0]
    assert (parsed.text, parsed.due, parsed.starred) == (text, due, star)
    assert tasks.parse(tasks.starred(line))[0].due == due
    assert tasks.parse(tasks.dated(line, "2027-01-04"))[0].due == "2027-01-04"
    assert tasks.parse(tasks.dated(line, None))[0].text == text


def test_dates_change_one_line_and_keep_the_star(client):
    note = create(
        client, title="Datum", customer="Beispiel AG", body="# A\n  - [ ] eins ⭐\n- [ ] zwei"
    )
    url = f"{URL}/{note['id']}"
    patch = {"line": 1, "expected": "  - [ ] eins ⭐", "op": "date", "date": "2026-12-29"}
    dated = client.post(f"{url}/lines", json=patch).json()
    assert dated["body"] == "# A\n  - [ ] eins ⏳ 2026-12-29 ⭐\n- [ ] zwei"
    assert client.post(f"{url}/lines", json=patch).status_code == 409
    line = {"line": 1, "expected": "  - [ ] eins ⏳ 2026-12-29 ⭐"}
    assert client.post(f"{url}/lines", json=line | {"op": "date", "date": "x"}).status_code == 422
    task = client.post(f"{url}/promote", json=line).json()["task"]
    assert (task["title"], task["status"], task["follow_up"], task["starred"]) == (
        "eins",
        "waiting",
        "2026-12-29",
        True,
    )
    cleared = client.patch(
        f"{URL}/{task['id']}/task", json={"revision": 1, "status": "open"}
    ).json()
    assert (cleared["status"], cleared["follow_up"]) == ("open", None)
    again = {"revision": 2, "status": "waiting", "follow_up": "2027-01-04"}
    assert client.patch(f"{URL}/{task['id']}/task", json=again).json()["follow_up"] == "2027-01-04"


def test_every_task_has_exactly_one_group(client, monkeypatch):
    monkeypatch.setattr(store, "now", lambda: "2026-12-03T12:00:00+00:00")
    lines = [
        "- [ ] fällig ⏳ 2026-12-17 ⭐",
        "- [ ] Stern ⏳ 2026-12-18 ⭐",
        "- [ ] geplant ⏳ 2026-12-18",
        "- [ ] alt",
        "- [x] fertig ⏳ 2026-12-01",
    ]
    client.put("/api/m/desk/daily/2026-12-03", json={"body": "\n".join(lines)})
    later = {"status": "waiting", "follow_up": "2026-12-20"}
    create(client, kind="task", title="Später", body="- [ ] Schritt\n- [ ] dringend ⭐", **later)
    create(client, kind="task", title="Fertig", status="done", body="- [ ] Rest")
    monkeypatch.setattr(store, "now", lambda: "2026-12-10T12:00:00+00:00")
    create(client, kind="task", title="Neu")

    def groups(day):
        with client.app.state.core.db.read() as conn:
            data = board.overview(conn, day)
        titles = {e["id"]: e["title"] for e in data["entries"]}
        return {r.get("text") or titles[r["task"]]: r["group"] for r in data["rows"]}

    assert groups(date(2026, 12, 17)) == {
        "fällig": "due",
        "Stern": "focus",
        "geplant": "planned",
        "alt": "stale",
        "fertig": "done",
        "Später": "planned",
        "Schritt": "planned",
        "dringend": "focus",
        "Fertig": "done",
        "Rest": "done",
        "Neu": "open",
    }
    assert groups(date(2026, 12, 16))["alt"] == "open"
    due = groups(date(2026, 12, 20))
    assert (due["geplant"], due["Später"], due["Schritt"]) == ("due", "due", "stale")


def test_the_age_of_a_task_follows_its_text(client, monkeypatch):
    def ages():
        rows = client.app.state.core.db.query("SELECT text, since FROM desk_tasks ORDER BY line")
        return [tuple(r) for r in rows]

    monkeypatch.setattr(store, "now", lambda: "2026-12-01T12:00:00+00:00")
    note = create(client, title="Alter", body="- [ ] a\n- [ ] b")
    monkeypatch.setattr(store, "now", lambda: "2026-12-10T12:00:00+00:00")
    fields = {k: note[k] for k in store.COLUMNS}
    body = "- [ ] neu\n- [x] b\n- [ ] a ⏳ 2026-12-20\n- [ ] a"
    client.put(f"{URL}/{note['id']}", json=fields | {"revision": 1, "body": body})
    assert ages() == [
        ("neu", "2026-12-10"),
        ("b", "2026-12-01"),
        ("a", "2026-12-01"),
        ("a", "2026-12-10"),
    ]
    # Unknown age after the update to this version: last change, or the daily note's day.
    client.put("/api/m/desk/daily/2026-11-20", json={"body": "- [ ] Log"})
    with client.app.state.core.db.write() as conn:
        store.index_all(conn)
    assert dict(ages()) == {
        "Log": "2026-11-20",
        "neu": "2026-12-10",
        "a": "2026-12-10",
        "b": "2026-12-10",
    }


def test_update_from_the_index_without_dates(tmp_path):
    from netdeck.db import Database, MigrationSet
    from netdeck.modules.desk import MODULE

    db = Database(tmp_path / "old.db")
    steps = MODULE.migrations.steps
    db.migrate([MigrationSet("desk", steps[:1])])
    with db.write() as conn:
        conn.execute(
            """INSERT INTO desk_entries (id, kind, status, body, created, modified)
               VALUES ('a', 'note', 'active', '- [ ] alt', ?, ?)""",
            ("2026-01-01T12:00:00+00:00", "2026-02-01T12:00:00+00:00"),
        )
    db.migrate([MODULE.migrations])
    assert tuple(db.query_one("SELECT text, since FROM desk_tasks")) == ("alt", "2026-02-01")
    db.close()


def line_of(client, entry_id, text):
    row = next(r for r in view(client)["rows"] if r["entry"] == entry_id and r.get("text") == text)
    return {"line": row["line"], "expected": row["raw"]}


def body_of(client, entry_id):
    return client.get(f"{URL}/{entry_id}").json()["body"]


def test_text_changes_keep_date_and_star(client):
    note = create(client, title="Text", body="1. [ ] alt ⏳ 2026-12-29 ⭐\n- [ ] zwei")
    url = f"{URL}/{note['id']}/lines"
    raw = "1. [ ] alt ⏳ 2026-12-29 ⭐"
    patch = {"line": 0, "expected": raw, "op": "text"}
    changed = client.post(url, json=patch | {"text": "  neuer\n Text "}).json()
    assert changed["body"].split("\n")[0] == "1. [ ] neuer Text ⏳ 2026-12-29 ⭐"
    back = {"line": 0, "expected": changed["body"].split("\n")[0], "op": "line"}
    assert client.post(url, json=back | {"text": "kein Task"}).status_code == 422
    assert (
        client.post(url, json=back | {"text": raw, "since": "2026-01-02"}).json()["body"]
        == (note["body"])
    )
    assert next(r for r in view(client)["rows"])["since"] == "2026-01-02"
    assert client.post(url, json=patch | {"text": " "}).status_code == 422
    dated = client.post(url, json=patch | {"text": "x ⏳ 2027-01-04"}).json()
    assert dated["body"].startswith("1. [ ] x ⏳ 2027-01-04 ⭐\n")

    task = create(client, kind="task", title="Alt", body="Text")
    url = f"{URL}/{task['id']}/task"
    assert client.patch(url, json={"revision": 1, "title": "Neu"}).json()["title"] == "Neu"
    assert client.patch(url, json={"revision": 2, "title": " "}).status_code == 422
    found = client.get(URL, params={"q": "Neu"}).json()["items"]
    assert [i["id"] for i in found] == [task["id"]]


BLOCK = "- [ ] eins\n  - [ ] unter\n\n    Text\n- [ ] zwei\n"


def test_removing_a_task_takes_its_nested_lines_and_can_be_undone(client):
    note = create(client, title="Weg", body="# A\n" + BLOCK)
    url = f"{URL}/{note['id']}"
    with client.app.state.core.db.write() as conn:
        conn.execute("UPDATE desk_tasks SET since='2026-01-02' WHERE text='unter'")
    result = client.post(f"{url}/remove", json=line_of(client, note["id"], "eins")).json()
    assert result["entry"]["body"] == "# A\n- [ ] zwei\n"
    restored = client.post(f"{url}/restore", json={"undo": result["undo"]}).json()
    assert restored["entry"]["body"] == note["body"]
    assert next(r for r in view(client)["rows"] if r["text"] == "unter")["since"] == "2026-01-02"

    # The place is gone: the task goes to the end instead of the wrong spot.
    result = client.post(f"{url}/remove", json=line_of(client, note["id"], "zwei")).json()
    fields = {k: note[k] for k in store.COLUMNS} | {"body": "Neu\n", "revision": 4}
    assert client.put(url, json=fields).status_code == 200
    restored = client.post(f"{url}/restore", json={"undo": result["undo"]}).json()
    assert restored["entry"]["body"] == "Neu\n- [ ] zwei\n"
    stale = client.post(f"{url}/remove", json={"line": 0, "expected": "- [ ] zwei"})
    assert stale.status_code == 409


def test_moving_a_task_and_back(client):
    source = create(
        client, title="Von", body="- Punkt\n  2. [x] eins ⭐\n     - [ ] unter\n  - Rest"
    )
    target = create(client, title="Nach", body="Intro\n\n## A\n- [ ] x")
    url = f"{URL}/{source['id']}"
    at = line_of(client, source["id"], "eins")
    moved = client.post(f"{url}/move", json=at | {"target": target["id"]}).json()
    assert moved["entry"]["body"] == "- Punkt\n  - Rest"
    assert moved["target"]["body"] == "Intro\n- [x] eins ⭐\n   - [ ] unter\n\n## A\n- [ ] x"
    back = {"undo": moved["undo"], "moved": moved["moved"]}
    client.post(f"{url}/restore", json=back)
    assert body_of(client, source["id"]) == source["body"]
    assert body_of(client, target["id"]) == target["body"]
    assert client.post(f"{url}/restore", json=back).status_code == 409
    assert body_of(client, source["id"]) == source["body"]

    closed = create(client, title="Zu", status="closed")
    task = create(client, kind="task", title="Task")
    fence = create(client, title="Code", body="```\noffen")
    for wrong in (source, closed, task, fence):
        response = client.post(f"{url}/move", json=at | {"target": wrong["id"]})
        assert response.status_code == 422, wrong["title"]
    assert client.post(f"{url}/move", json=at).status_code == 422
    assert body_of(client, source["id"]) == source["body"]


def test_moving_creates_and_clears_daily_notes(client):
    first, second = "2026-12-03", "2026-12-04"
    day = "/api/m/desk/daily/"
    entry = client.put(day + first, json={"body": "- [ ] Anruf"}).json()
    url = f"{URL}/{entry['id']}"
    moved = client.post(
        f"{url}/move", json={"line": 0, "expected": "- [ ] Anruf", "day": second}
    ).json()
    assert moved["entry"] is None and client.get(day + first).json() is None
    assert client.get(day + second).json()["body"] == "- [ ] Anruf"
    back = {"undo": moved["undo"], "moved": moved["moved"], "day": first}
    assert client.post(f"{url}/restore", json=back).json()["target"] is None
    assert client.get(day + first).json()["body"] == "- [ ] Anruf"
    assert client.get(day + second).json() is None
