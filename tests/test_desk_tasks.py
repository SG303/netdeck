"""Desk tasks (issue #25, stage 2): parser, index, patches, task notes, Tasks view."""

from __future__ import annotations

import pytest

from netdeck.modules.desk import store, tasks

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
    }
    client.patch(f"{URL}/{task['id']}/task", json={"revision": task["revision"], "done": True})
    assert view(client)["progress"][project["id"]]["done"] == 2
    assert any(r["entry"] == closed["id"] for r in view(client, closed=True)["rows"])
