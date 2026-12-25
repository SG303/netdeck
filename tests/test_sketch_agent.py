"""Sketch tools for agents (issue #54, stage 3): draw, read back, extend, keep in place."""

from __future__ import annotations

import base64
import copy
import io
import json
import math

import pytest
from PIL import Image

from netdeck.modules.sketch.drawing import Drawing, box_of, center, crosses, overlaps, points_of
from test_agent import Agent
from test_sketch import API, URL, get, picture, restore, versions

TOPOLOGY = {
    "devices": [
        {"id": "wan", "text": "Internet", "shape": "ellipse"},
        {"id": "fw1", "text": "Firewall 1\naktiv", "color": "red"},
        {"id": "fw2", "text": "Firewall 2\nstandby", "color": "red"},
        {"id": "core", "text": "Core-Switch 192.0.2.1", "color": "blue"},
        *({"id": f"acc{n}", "text": f"Access {n}", "color": "green"} for n in range(1, 4)),
    ],
    "links": [
        {"from": "wan", "to": "fw1"},
        {"from": "wan", "to": "fw2"},
        {"from": "fw1", "to": "fw2", "text": "HA", "style": "dashed"},
        {"from": "fw1", "to": "core", "text": "LACP"},
        {"from": "fw2", "to": "core", "text": "LACP"},
        *({"from": "core", "to": f"acc{n}"} for n in range(1, 4)),
    ],
}


@pytest.fixture
def agent(client):
    return Agent(client)


@pytest.fixture
def sketch(agent):
    return agent("sketch_create", title="Zielbild", customer="Beispiel AG", **TOPOLOGY)


def ends(sketch):
    return {(link["from"], link["to"], link["text"]) for link in sketch["links"]}


def boxes(sketch):
    return {d["id"]: (d["x"], d["y"], d["width"], d["height"]) for d in sketch["devices"]}


def elements(client, sketch):
    return {e["id"]: e for e in get(client, sketch)["scene"]["elements"]}


def touching(sketch, scene):
    """Every link ends right outside of the two devices it names."""
    at = boxes(sketch)
    for link in sketch["links"]:
        points = points_of(scene[link["id"]])
        for key, (x, y) in ((link["from"], points[0]), (link["to"], points[-1])):
            bx, by, bw, bh = at[key]
            assert not (bx < x < bx + bw and by < y < by + bh) or link["from"] == "wan"
            dx, dy = max(bx - x, 0, x - bx - bw), max(by - y, 0, y - by - bh)
            assert math.hypot(dx, dy) < 30, link


def test_a_topology_reads_back_as_it_was_described(client, agent, sketch):
    read = agent("sketch_get", sketch_id=sketch["id"])
    assert read == sketch
    assert {d["id"]: (d["text"], d.get("color")) for d in read["devices"]} == {
        d["id"]: (d["text"].replace("\n", " "), d.get("color")) for d in TOPOLOGY["devices"]
    }
    assert ends(read) == {(k["from"], k["to"], k.get("text", "")) for k in TOPOLOGY["links"]}
    assert [k["style"] for k in read["links"] if k["text"] == "HA"] == ["dashed"]
    assert read["other"] == {} and read["customer"] == "Beispiel AG"
    # From top to bottom: internet, firewalls side by side, core, access.
    at = boxes(read)
    assert at["wan"][1] < at["fw1"][1] == at["fw2"][1] < at["core"][1] < at["acc1"][1]
    assert at["acc1"][1] == at["acc2"][1] == at["acc3"][1]
    placed = list(at.values())
    assert not any(overlaps(a, b, 20) for a in placed for b in placed if a is not b)
    touching(read, elements(client, sketch))
    found = agent("sketch_search", query="core-switch lacp")
    assert found["total"] == 1 and found["items"][0]["id"] == sketch["id"]


def test_extending_leaves_everything_in_place_and_can_be_undone(client, agent, sketch):
    before = elements(client, sketch)
    changed = agent(
        "sketch_change",
        sketch_id=sketch["id"],
        revision=1,
        add_devices=[
            {"id": "srv", "text": "Server"},
            {"id": "lte", "text": "LTE Backup"},
            {"id": "lab1", "text": "Labor 1"},
            {"id": "lab2", "text": "Labor 2"},
        ],
        add_links=[
            {"from": "core", "to": "srv"},
            {"from": "lte", "to": "fw2", "style": "dashed"},
            {"from": "lab1", "to": "lab2"},
        ],
        add_texts=[{"text": "Umbau in zwei Schritten"}],
    )
    after = elements(client, sketch)
    ignored = {"boundElements", "version", "versionNonce", "updated"}
    for key, element in before.items():
        assert {k: v for k, v in after[key].items() if k not in ignored} == {
            k: v for k, v in element.items() if k not in ignored
        }
    assert ends(changed) == ends(sketch) | {
        ("core", "srv", ""),
        ("lte", "fw2", ""),
        ("lab1", "lab2", ""),
    }
    placed = [box_of(e) for e in after.values() if e["type"] not in ("arrow", "text")]
    assert not any(overlaps(a, b, 20) for a in placed for b in placed if a is not b)
    at = boxes(changed)
    assert at["srv"][1] == at["acc1"][1] and at["lte"][1] < at["fw2"][1]
    # The new links lead past the other devices.
    for link in changed["links"]:
        if {"srv", "lte"} & {link["from"], link["to"]}:
            start, end = (center(at[link[k]]) for k in ("from", "to"))
            others = [b for k, b in at.items() if k not in (link["from"], link["to"])]
            assert not any(crosses(start, end, b) for b in others)
    touching(changed, after)

    kept = versions(client, sketch)
    assert [v["reason"] for v in kept] == ["agent"]
    back = restore(client, changed, kept[0]).json()
    assert {e["id"]: e for e in back["scene"]["elements"]} == before


def test_every_agent_change_keeps_a_version(client, agent, sketch):
    for revision in (1, 2, 3):
        agent(
            "sketch_change",
            sketch_id=sketch["id"],
            revision=revision,
            update=[{"id": "core", "text": f"Core {revision}"}],
        )
    assert [v["reason"] for v in versions(client, sketch)] == ["agent"] * 3


def test_an_outdated_revision_or_a_wrong_id_changes_nothing(client, agent, sketch):
    move = {"update": [{"id": "core", "x": 0, "y": 0}]}
    agent("sketch_change", sketch_id=sketch["id"], revision=1, title="Neu")
    assert "changed since" in agent.error(
        "sketch_change", sketch_id=sketch["id"], revision=1, **move
    )
    for request, message in (
        ({"add_links": [{"from": "core", "to": "nas"}]}, "no device 'nas'"),
        ({"add_links": [{"from": "core", "to": "core"}]}, "itself"),
        ({"add_devices": [{"id": "core", "text": "x"}]}, "already in use"),
        ({"add_devices": [{"id": "a", "text": "x", "x": 1}]}, "both x and y"),
        ({"update": [{"id": "nas", "text": "x"}]}, "no element 'nas'"),
        ({"update": [{"id": sketch["links"][0]["id"], "color": "red"}]}, "is a link"),
        ({"remove": ["nas"]}, "no element 'nas'"),
        ({"remove": [d["id"] for d in sketch["devices"]]}, "would empty"),
        ({"add_devices": [{"id": "a", "text": "x", "size": 3}]}, "size"),
    ):
        assert message in agent.error(
            "sketch_change", sketch_id=sketch["id"], revision=2, **request
        )
    assert get(client, sketch)["revision"] == 2
    assert "nicht gefunden" in agent.error("sketch_get", sketch_id="nope")
    assert "at least one" in agent.error("sketch_create", title="Leer", devices=[])


def test_moving_and_renaming_take_label_and_links_along(client, agent, sketch):
    moved = agent(
        "sketch_change",
        sketch_id=sketch["id"],
        revision=1,
        update=[
            {"id": "core", "x": 900, "y": 700},
            {
                "id": "acc1",
                "text": "Access Erdgeschoss Nord mit sehr langem Namen",
                "color": "gray",
            },
        ],
    )
    scene = elements(client, sketch)
    at = boxes(moved)
    assert at["core"][:2] == (900, 700)
    assert at["acc1"][:2] == boxes(sketch)["acc1"][:2]  # it grows, but keeps its corner
    label = next(e for e in scene.values() if e.get("containerId") == "core")
    assert label["x"] + label["width"] / 2 == pytest.approx(900 + at["core"][2] / 2)
    assert {k: v for k, v in at.items() if k not in ("core", "acc1")} == {
        k: v for k, v in boxes(sketch).items() if k not in ("core", "acc1")
    }
    touching(moved, scene)
    lacp = next(k["id"] for k in moved["links"] if k["text"] == "LACP")
    text = next(e for e in scene.values() if e.get("containerId") == lacp)
    (x1, y1), (x2, y2) = points_of(scene[lacp])
    assert text["x"] + text["width"] / 2 == pytest.approx((x1 + x2) / 2)
    assert text["y"] + text["height"] / 2 == pytest.approx((y1 + y2) / 2)


def test_removing_a_device_takes_its_links_and_no_traces_stay(client, agent, sketch):
    left = agent("sketch_change", sketch_id=sketch["id"], revision=1, remove=["fw2"])
    assert "fw2" not in boxes(left)
    assert ends(left) == {link for link in ends(sketch) if "fw2" not in link[:2]}
    scene = elements(client, sketch)
    for element in scene.values():
        assert element.get("containerId") in (None, *scene)
        assert all(bound["id"] in scene for bound in element["boundElements"])


def test_two_links_between_the_same_devices_stay_apart():
    drawing = Drawing([])
    drawing.add(
        [{"id": i, "text": i, "shape": "rectangle", "color": "none"} for i in ("core1", "core2")],
        [
            {"from": a, "to": b, "text": "", "arrow": "", "style": "solid"}
            for a, b in (("core1", "core2"), ("core2", "core1"), ("core1", "core2"))
        ],
        [],
    )
    drawing.update("core2", {"x": 400, "y": 300})
    starts = sorted(max(points_of(line), key=lambda p: p[1]) for line in drawing.lines)
    gaps = [math.dist(a, b) for a, b in zip(starts, starts[1:], strict=False)]
    assert len(gaps) == 2 and all(gap == pytest.approx(26) for gap in gaps)


def hand(kind, element_id, x, y, width=0, height=0, **more):
    return {"id": element_id, "type": kind, "x": x, "y": y, "width": width, "height": height} | more


def test_drawings_made_by_hand_are_understood_and_kept():
    """Loose texts, unbound lines, an icon from the library and freehand strokes."""
    icon = [
        hand("line", f"r{n}", 500, 100 + n * 20, 80, 0, points=[[0, 0], [80, 0]], groupIds=["r"])
        for n in range(4)
    ]
    together = {"groupIds": ["moved-together"]}
    scene = [
        hand("rectangle", "zone", -50, -50, 420, 400),
        hand("text", "zt", -30, -40, 60, 25, text="DMZ", originalText="DMZ"),
        hand("rectangle", "a", 0, 0, 120, 60, **together),
        hand("text", "at", 20, 15, 60, 25, text="Proxy", originalText="Proxy", **together),
        hand("rectangle", "b", 0, 200, 120, 60, **together),
        hand("text", "bt", 20, 215, 60, 25, text="Mail", originalText="Mail", **together),
        hand("line", "ab", 60, 65, 0, 130, points=[[0, 0], [0, 130]]),
        *icon,
        hand("text", "rt", 510, 170, 60, 25, text="Router", originalText="Router"),
        hand(
            "arrow", "ra", 495, 130, 370, 100, points=[[0, 0], [-370, -100]], endArrowhead="arrow"
        ),
        hand("line", "deco", 800, 800, 50, 0, points=[[0, 0], [50, 0]]),
        hand("freedraw", "scribble", 700, 0, 30, 30, points=[[0, 0], [30, 30]]),
    ]
    drawing = Drawing(copy.deepcopy(scene))
    read = drawing.describe()
    assert {(d["id"], d["text"], d["shape"], d.get("inside")) for d in read["devices"]} == {
        ("zone", "DMZ", "rectangle", None),
        ("a", "Proxy", "rectangle", "zone"),
        ("b", "Mail", "rectangle", "zone"),
        ("r", "Router", "icon", None),
    }
    assert {(k["from"], k["to"], k["arrow"]) for k in read["links"]} == {
        ("a", "b", ""),
        ("r", "a", "to"),
    }
    assert read["texts"] == [] and read["other"] == {"freedraw": 1, "line": 1}

    device = {"id": "sw", "text": "Switch", "shape": "rectangle", "color": "none"}
    link = {"from": "r", "to": "sw", "text": "Gi1", "arrow": "", "style": "solid"}
    drawing.add([device], [link], [])
    kept = {e["id"]: e for e in drawing.elements}
    assert all(kept[e["id"]] == e for e in scene)
    assert ("r", "sw") in {(k["from"], k["to"]) for k in drawing.describe()["links"]}
    # Moving the icon takes its name and the lines along, although nothing is bound to it.
    drawing.update("r", {"x": 900, "y": 500})
    assert drawing.box("r")[:2] == (900, 500)
    assert drawing.text("r") == "Router"
    assert ("r", "a") in {(k["from"], k["to"]) for k in drawing.describe()["links"]}
    json.dumps(drawing.elements)


def test_large_drawings_stay_quick():
    devices = [
        {"id": f"d{n}", "text": f"Access {n}", "shape": "rectangle", "color": "none"}
        for n in range(200)
    ]
    links = [
        {"from": f"d{(n - 1) // 8}", "to": f"d{n}", "text": "", "arrow": "", "style": "solid"}
        for n in range(1, 200)
    ]
    drawing = Drawing([])
    drawing.add(devices, links, [])
    placed = [drawing.box(d["id"]) for d in devices]
    assert not any(overlaps(a, b) for n, a in enumerate(placed) for b in placed[n + 1 :])


def sketch_png(agent, sketch):
    result = agent.raw("sketch_image", sketch_id=sketch["id"])
    assert not result.get("isError"), result
    [shown] = result["content"]
    assert shown["type"] == "image" and shown["mimeType"] == "image/png"
    raw = base64.b64decode(shown["data"], validate=True)
    assert raw.startswith(b"\x89PNG\r\n\x1a\n")
    with Image.open(io.BytesIO(raw), formats=["PNG"]) as image:
        return image.convert("RGB")


def test_agent_sketch_has_a_current_png_without_opening_it(client, agent, sketch):
    initial = sketch_png(agent, sketch)
    assert (255, 201, 201) in initial.get_flattened_data()  # firewall fill
    entry = f"{URL}/{sketch['id']}"
    preview = base64.b64encode(picture()).decode()
    assert (
        client.put(f"{entry}/preview", json={"revision": 1, "preview": preview}).status_code == 200
    )
    changed = agent(
        "sketch_change", sketch_id=sketch["id"], revision=1, add_texts=[{"text": "Neu"}]
    )
    assert sketch_png(agent, changed).height > initial.height
    assert not get(client, changed)["preview"]  # the on-demand picture is read-only


@pytest.mark.parametrize("kind", ["PNG", "WEBP"])
def test_the_browser_preview_is_delivered_as_png(client, agent, sketch, kind):
    entry = f"{URL}/{sketch['id']}"
    raw = picture("blue", kind)
    preview = base64.b64encode(raw).decode()
    assert (
        client.put(f"{entry}/preview", json={"revision": 9, "preview": preview}).status_code == 409
    )
    assert client.put(f"{entry}/preview", json={"revision": 1, "preview": ""}).status_code == 422
    assert (
        client.put(f"{entry}/preview", json={"revision": 1, "preview": preview}).status_code == 200
    )
    with Image.open(io.BytesIO(raw)) as original:
        assert sketch_png(agent, sketch).tobytes() == original.convert("RGB").tobytes()
    # The picture is no change: same revision, same place in the list.
    card = client.get(f"{entry}/card").json()
    assert card["revision"] == 1 and card["modified"] == sketch["modified"]


def test_missing_or_broken_previews_for_complex_sketches_return_text(client, agent):
    sketch = client.post(
        URL,
        json={
            "id": "0b9f2a1c-1111-4222-8333-444455556666",
            "elements": [hand("freedraw", "stroke", 0, 0, points=[[0, 0], [2, 3]])],
        },
    ).json()
    entry = f"{URL}/{sketch['id']}"
    assert "sketch_get" in agent.error("sketch_image", sketch_id=sketch["id"])
    broken = base64.b64encode(b"\x89PNG\r\n\x1a\n").decode()
    assert (
        client.put(f"{entry}/preview", json={"revision": 1, "preview": broken}).status_code == 200
    )
    assert "sketch_get" in agent.error("sketch_image", sketch_id=sketch["id"])


def test_images_of_the_user_survive_an_agent_change(client, agent):
    raw = base64.b64encode(picture()).decode()
    shot = hand("image", "shot", 0, 0, 100, 100, fileId="f1")
    created = client.post(
        URL,
        json={
            "id": "0b9f2a1c-1111-4222-8333-444455556666",
            "title": "Foto",
            "elements": [shot],
            "images": {"f1": raw},
        },
    ).json()
    agent(
        "sketch_change",
        sketch_id=created["id"],
        revision=1,
        add_devices=[{"id": "sw", "text": "Switch"}],
        add_links=[{"from": "shot", "to": "sw"}],
    )
    name = get(client, created)["scene"]["files"]["f1"]["name"]
    assert client.get(f"{API}/images/{name}").content == picture()


def test_shared_style_for_new_elements_and_explicit_overrides(client, agent):
    url = f"{API}/style"
    assert client.get(url).json() == {}
    style = {
        "fontFamily": 6,
        "fontSize": 36,
        "strokeWidth": 4,
        "roughness": 0,
        "strokeColor": "#123456",
        "backgroundColor": "#abcdef",
        "fillStyle": "hachure",
        "strokeStyle": "dotted",
        "roundness": "sharp",
        "opacity": 70,
        "startArrowhead": None,
        "endArrowhead": "triangle",
    }
    assert client.put(url, json=style).json() == style
    for invalid in ({"roughness": 3}, {"fontFamily": 100}, {"elements": []}):
        assert client.put(url, json=invalid).status_code == 422
    sketch = agent("sketch_create", title="Style", **TOPOLOGY)
    scene = elements(client, sketch)
    assert scene["wan"]["backgroundColor"] == "#abcdef"
    assert scene["fw1"]["backgroundColor"] == "#ffc9c9"
    assert scene["fw1"]["roundness"] is None
    for e in scene.values():
        assert e["roughness"] == 0 and e["strokeColor"] == "#123456"
        if e["type"] == "text":
            assert e["fontSize"] == 36 and e["fontFamily"] == 6
        if e["type"] == "arrow":
            assert e["endArrowhead"] == "triangle"
    assert {link["style"] for link in sketch["links"]} == {"dotted", "dashed"}
    assert client.put(url, json={"fontSize": 16, "roughness": 2}).is_success
    changed = agent(
        "sketch_change",
        sketch_id=sketch["id"],
        revision=1,
        update=[{"id": "wan", "text": "WAN"}],
        add_devices=[{"id": "new", "text": "New"}],
        add_texts=[{"text": "Note"}],
        new_style={"fontFamily": 3},
    )
    after = elements(client, changed)
    assert after["new"]["roughness"] == 2 and after["wan"]["roughness"] == 0
    labels = {e["originalText"]: e for e in after.values() if e["type"] == "text"}
    assert labels["WAN"]["fontSize"] == 36 and labels["WAN"]["fontFamily"] == 6
    for name in ("New", "Note"):
        assert labels[name]["fontFamily"] == 3 and labels[name]["fontSize"] == 16
    assert client.put(url, json={}).json() == {}
    assert client.get(url).json() == {}
