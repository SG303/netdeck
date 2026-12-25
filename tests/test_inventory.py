"""Stage 3 inventory, links and capacity planning."""

from copy import deepcopy

from netdeck.modules.survey import routes
from netdeck.modules.survey.library import Library, bundled
from test_assessment import RACK, ROOM, A, B, answer, create, save

SW, LINK, FLOOR, BUILDING = (str(i) * 32 for i in range(4, 8))


def item(kind, site=A, quantity=1, parent=None, rack=None, **details):
    return dict(
        site=site,
        kind=kind,
        name=kind,
        parent=parent,
        rack=rack,
        quantity=quantity,
        details=details,
    )


def test_full_and_short_paths_and_cable_validation(client):
    path = create(client)
    objects = {
        BUILDING: item("building"),
        FLOOR: item("floor", parent=BUILDING),
        ROOM: item("room", parent=FLOOR),
        RACK: item("rack", parent=ROOM),
        SW: item("switch", rack=RACK, quantity=3, ports=24),
        B: item("switch", site="b" * 32),
        LINK: item("link", a=SW, b=B, fibers=12, used=4, reserved=2),
    }
    save(client, path, 1, sites={A: "A", "b" * 32: "B"}, objects=objects)
    data = client.get(path).json()["data"]
    assert data["objects"][LINK]["details"]["a"] == SW
    for key, bad in [
        (RACK, item("rack", parent=SW)),
        (FLOOR, item("floor", parent=ROOM)),
        (SW, item("switch", quantity=3, serial="x")),
        (LINK, item("link", fibers=12, used=11, reserved=2)),
        (SW, item("switch", ports=24, used=25)),
    ]:
        assert client.patch(path, json={"revision": 2, "objects": {key: bad}}).status_code == 422
    assert client.get(path).json()["data"] == data


def metric(ev, key, resource):
    return next(m for m in ev["sizing"]["racks"][key]["metrics"] if m["key"] == resource)


def test_capacity_sources_growth_shortfalls_and_corrections(client):
    path = create(client)
    other = "f" * 32
    rack = item(
        "rack",
        strategy="manual",
        demand=40,
        capacity=48,
        poe_source="manual",
        poe_demand=100,
        budget=95,
        units=10,
        space=10,
    )
    ev = save(client, path, 1, sites={A: "Nord"}, objects={RACK: rack, other: rack})
    assert metric(ev, RACK, "ports")["needed"] == 48
    assert metric(ev, RACK, "poe")["delta"] == -25
    assert metric(ev, RACK, "space")["delta"] == -2
    assert (
        len([e for e in ev["entries"] if e["context"] == RACK and e["severity"] == "conflict"]) == 2
    )
    rack["details"]["growth"] = 10
    ev = save(client, path, 2, objects={RACK: rack})
    assert metric(ev, RACK, "ports")["grown"] == 44
    assert metric(ev, RACK, "ports")["needed"] == 53
    assert metric(ev, other, "ports")["needed"] == 48
    rack["details"]["corrections"] = {"ports": {"value": 55, "reason": " "}}
    assert client.patch(path, json={"revision": 3, "objects": {RACK: rack}}).status_code == 422
    rack["details"]["corrections"]["ports"]["reason"] = "Vorgabe"
    ev = save(client, path, 3, objects={RACK: rack})
    assert metric(ev, RACK, "ports")["needed"] == 55
    assert metric(ev, RACK, "ports")["calculated"] == 53
    assert metric(ev, RACK, "power")["delta"] is None


def test_grouped_cables_optics_sharing_and_licensing(client):
    path = create(client)
    ev = save(
        client,
        path,
        1,
        sites={A: "Nord"},
        objects={
            RACK: item("rack", strategy="inventory"),
            SW: item("switch", rack=RACK, quantity=2, ports=24, budget=200, nac=False),
            ROOM: item(
                "device",
                rack=RACK,
                quantity=10,
                connections=1,
                shared="A",
                poe=0,
                nac=True,
                managed=False,
            ),
            FLOOR: item(
                "device",
                rack=RACK,
                quantity=10,
                connections=1,
                shared="A",
                poe=10,
                nac=True,
                managed=False,
            ),
            LINK: item(
                "link",
                quantity=2,
                a=SW,
                b=RACK,
                optic_a="LR",
                optic_b="LR",
                path="A",
                redundant="U",
            ),
        },
    )
    assert metric(ev, RACK, "ports")["needed"] == 12
    assert metric(ev, RACK, "ports")["available"] == 48
    assert metric(ev, RACK, "poe")["needed"] == 120
    assert metric(ev, RACK, "uplinks")["available"] == 2
    counts = ev["sizing"]
    assert counts["managed"] == 2 and counts["nac"] == 20
    assert counts["licenses"] is None
    assert counts["optics"][0]["count"] == 4
    assert counts["common_paths"] == [[LINK]]
    ev = save(client, path, 2, fields={"plan": {"license_model": "endpoint", "per_license": 8}})
    assert ev["sizing"]["licenses"] == 3


def test_inactive_answers_do_not_contribute_and_defaults_are_pinned(client):
    path = create(client)
    assert client.put("/api/m/survey/margins", json={"ports": 30}).status_code == 200
    assert client.get(create(client)).json()["data"]["fields"]["plan"]["margins"]["ports"] == 30
    scope = dict(topics=[], depth="compact", include=["lan.ports.manual"])
    ev = save(
        client,
        path,
        1,
        sites={A: "A"},
        objects={RACK: item("rack")},
        fields={"scope": scope},
        answers={RACK + ":lan.ports.manual": {"state": "answered", "value": 40}},
    )
    assert metric(ev, RACK, "ports")["needed"] == 48
    scope["include"] = []
    ev = save(client, path, 2, fields={"scope": scope})
    assert metric(ev, RACK, "ports")["needed"] is None
    scope["include"] = ["lan.ports.manual"]
    ev = save(client, path, 3, fields={"scope": scope})
    assert metric(ev, RACK, "ports")["needed"] is None


def test_split_shared_ports_and_evidence(client):
    url = create(client)
    shared = dict(shared="Row A", connections=1, poe=10, split_group=ROOM)
    ev = save(
        client,
        url,
        1,
        sites={A: "A"},
        objects={
            RACK: item("rack", strategy="inventory"),
            ROOM: item("device", quantity=3, rack=RACK, **shared),
            FLOOR: item("device", quantity=1, rack=RACK, **shared),
            SW: item("device", quantity=2, rack=RACK, connections=1, shared="Row A", poe=0),
        },
        fields={"scope": dict(topics=[], depth="compact", include=["lan.ports.evidence"])},
        answers={RACK + ":lan.ports.evidence": {"state": "answered", "value": ["snapshot"]}},
    )
    assert metric(ev, RACK, "ports")["base"] == 4
    assert metric(ev, RACK, "poe")["base"] == 40
    assert ev["sizing"]["racks"][RACK]["warnings"]


def test_decimal_power_and_profile_difference(client):
    url = create(client)
    ev = save(
        client,
        url,
        1,
        sites={A: "A"},
        objects={
            RACK: item("rack", strategy="inventory", poe_margin=0),
            SW: item("device", rack=RACK, quantity=3, poe=0.1, connections=1),
            ROOM: item("device", rack=RACK, quantity=1, poe=2.7, connections=1),
        },
        fields={"scope": dict(topics=[], depth="compact", include=["lan.ports.bundle"])},
        answers={
            RACK + ":lan.ports.bundle": {
                "state": "answered",
                "value": [{"field_3": 4, "field_6": 5}],
            }
        },
    )
    assert metric(ev, RACK, "poe")["needed"] == 3
    assert any("PoE" in text for text in ev["sizing"]["racks"][RACK]["warnings"])


def test_remove_only_unreferenced_inventory(client):
    url = create(client)
    save(
        client,
        url,
        1,
        sites={A: "A"},
        objects={RACK: item("rack"), SW: item("switch", rack=RACK), LINK: item("link", a=SW)},
    )
    for patch in ({"sites": {A: None}}, {"objects": {RACK: None}}, {"objects": {SW: None}}):
        assert client.patch(url, json={"revision": 2, **patch}).status_code == 422
    save(client, url, 2, objects={LINK: None})
    save(client, url, 3, objects={SW: None})
    save(client, url, 4, objects={RACK: None})
    save(client, url, 5, sites={A: None})
    assert not client.get(url).json()["data"]["objects"]
    assert not client.get(url).json()["data"]["sites"]


def test_remove_context_and_its_dependencies_together(client):
    from test_assessment import answer

    path = create(client)
    key = SW + ":power.poe.budget"
    task = dict(context=SW, question="", description="Done", status="resolved")
    save(
        client,
        path,
        1,
        sites={A: "A"},
        objects={SW: item("switch")},
        answers={key: answer(120)},
        tasks={B: task},
    )
    assert client.patch(path, json=dict(revision=2, objects={SW: None})).status_code == 422
    save(client, path, 2, objects={SW: None}, tasks={B: None}, answers={key: None})
    assert not client.get(path).json()["data"]["objects"]
    save(client, path, 3, objects={SW: item("switch")}, answers={key: answer(120)})
    save(client, path, 4, answers={key: {}})
    save(client, path, 5, objects={SW: None})


def test_removed_links_and_non_uplinks(client):
    path = create(client)
    link = dict(a=SW, b=B, optic_a="SX", optic_b="SX", path="P", redundant="pair")
    objects = {
        RACK: item("rack", required_uplinks=2),
        SW: item("switch", rack=RACK, uplinks=2),
        B: item("switch"),
        LINK: item("link", **link, uplink=False),
    }

    def available(ev):
        return ev["sizing"]["racks"][RACK]["metrics"][4]["available"]

    assert available(save(client, path, 1, sites={A: "A"}, objects=objects)) == 2
    ev = save(
        client,
        path,
        2,
        objects={LINK: item("link", **link), FLOOR: item("link", **link, action="remove")},
    )
    size = ev["sizing"]
    assert available(ev) == 1 and size["links"] == 1 and size["optics"][0]["count"] == 2
    assert not size["common_paths"]
    assert (
        available(save(client, path, 3, objects={LINK: item("link", **link, action="remove")})) == 0
    )


def test_power_supply_loss_is_separate_from_normal_operation(client):
    from test_assessment import answer

    path = create(client)
    fields = {"scope": dict(depth="compact", topics=[], include=["lan.resilience.power"])}
    objects = {
        RACK: item("rack", poe_source="manual", poe_demand=450, poe_margin=0),
        SW: item("switch", rack=RACK),
    }
    values = {
        "lan.resilience.power": True,
        "power.poe.budget": 740,
        "power.poe.shed": True,
        "power.poe.survive": 370,
    }
    ev = save(
        client,
        path,
        1,
        fields=fields,
        sites={A: "A"},
        objects=objects,
        answers={SW + ":" + k: answer(v) for k, v in values.items()},
    )

    def conflicts(ev):
        return [
            f["message"]
            for f in ev["entries"]
            if f["type"] == "raise_finding" and f["severity"] == "conflict"
        ]

    assert ev["sizing"]["racks"][RACK]["metrics"][1]["delta"] == 290
    assert len(conflicts(ev)) == 1 and "Netzteilausfall" in conflicts(ev)[0]
    assert not conflicts(save(client, path, 2, answers={SW + ":power.poe.shed": answer(False)}))
    ev = save(
        client,
        path,
        3,
        answers={
            SW + ":power.poe.shed": answer(True),
            SW + ":power.poe.survive": {"state": "unknown"},
        },
    )
    assert not conflicts(ev) and ev["sizing"]["racks"][RACK]["warnings"]


def test_rarely_used_ports_and_poe_reserve_from_answers_count(client):
    path = create(client)
    questions = ["lan.ports.strategy", "lan.ports.used", "lan.ports.idle", "power.poe.margin"]
    rack = item("rack", port_margin=0, poe_source="manual", poe_demand=100)
    answers = dict(zip(questions, ["used", 20, 4, 50], strict=True))
    ev = save(
        client,
        path,
        1,
        sites={A: "A"},
        objects={RACK: rack},
        fields={"scope": dict(topics=[], depth="compact", include=questions)},
        answers={RACK + ":" + k: answer(v) for k, v in answers.items()},
    )
    assert metric(ev, RACK, "ports")["needed"] == 24
    assert ev["sizing"]["racks"][RACK]["additional"] == 4
    assert metric(ev, RACK, "poe")["needed"] == 150
    # Values entered at the rack take precedence over the answers.
    rack["details"].update(demand=30, poe_margin=0)
    ev = save(client, path, 2, objects={RACK: rack})
    assert metric(ev, RACK, "ports")["needed"] == 30
    assert metric(ev, RACK, "poe")["needed"] == 100
    ev = save(client, path, 3, answers={RACK + ":lan.ports.strategy": answer("manual")})
    assert ev["sizing"]["racks"][RACK]["additional"] == 0


def test_outlet_strategy_counts_sockets_and_keeps_older_assessments(client, monkeypatch):
    def needed(key):
        path = create(client)
        ev = save(
            client,
            path,
            1,
            sites={A: "A"},
            objects={RACK: item("rack", port_margin=0)},
            fields={"scope": dict(topics=[], depth="compact", include=["lan.ports.strategy"])},
            answers={RACK + ":lan.ports.strategy": answer("outlets"), RACK + ":" + key: answer(30)},
        )
        return metric(ev, RACK, "ports")["needed"]

    assert needed("passive.copper.sockets") == 30
    old = deepcopy(bundled().data)
    old["metadata"]["retired_ids"].remove("passive.copper.all")
    next(q for q in old["questions"] if q["id"] == "passive.copper.sockets")["id"] = (
        "passive.copper.all"
    )
    for rule in old["rules"]:
        for action in rule["actions"]:
            if action.get("target") == "passive.copper.sockets":
                action["target"] = "passive.copper.all"
    library = Library(old)
    monkeypatch.setattr(routes, "bundled", lambda: library)
    assert needed("passive.copper.all") == 30
