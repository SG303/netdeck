import base64
import io
from copy import deepcopy

import openpyxl
from PIL import Image

from conftest import make_client
from netdeck.modules.mac.compare import Capture, Plan, Review, evaluate

API = "/api/m/mac"
MAC = "0011.2233.440"


def table(*items):
    return "\n".join(f"{vlan} {MAC}{suffix} dynamic Gi{port}" for suffix, vlan, port in items)


def capture(raw, minute=0, **kwargs):
    return dict(raw=raw, time=f"2026-01-01T12:{minute:02}:00Z", **kwargs)


def switch(name, after, raw, stage="1"):
    return dict(name=name, after=after, stage=stage, captures=[capture(raw)])


def plan(*switches, **kwargs):
    return Plan(active=["1"], switches=list(switches), **kwargs)


def test_stack_and_stages():
    p = plan(
        switch("A", False, table((1, 10, 1), (2, 10, 2))),
        switch("B", False, table((3, 20, 1), (3, 30, 1), (3, 40, 1))),
        switch("C", False, table((4, 10, 2), (5, 10, 3), (5, 10, 4))),
        switch("D", False, table((6, 50, 2)), "2"),
        switch(
            "Stack",
            True,
            table(
                (1, 110, 8),
                (2, 22, 2),
                (3, 20, 1),
                (3, 40, 1),
                (4, 110, 4),
                (5, 110, 3),
                (7, 20, 8),
            ),
        ),
        vlans={"10": "110"},
        ports={"C/Gi2": "Stack/Gi5"},
    )
    report = evaluate(p)
    assert report["counts"] == {
        "Korrekt": 3,
        "Anderes VLAN": 1,
        "Fehlend": 1,
        "Anderer Port": 1,
        "Unklar": 1,
        "Neu": 1,
    }
    assert "Etappen 2" in report["warnings"][0]
    assert all(not r["mac"].endswith("6") for r in report["rows"])
    assert report["rows"][0]["vendor"]
    p.active.append("2")
    assert "Fehlend" not in evaluate(p)["counts"]


def test_history_and_partial():
    old = table((1, 10, 1))
    p = plan(switch("A", False, old), switch("B", True, old))
    later = table((2, 20, 1))
    c = p.switches[-1].captures
    c.append(type(c[0])(**capture(later, 1)))
    r = evaluate(p)["rows"][0]
    assert r["cumulative"] == "Ja" and r["status"] == "Fehlend" and r["first"]
    c.append(type(c[0])(**capture(later + "\n--More--", 2, accepted=True)))
    assert evaluate(p)["rows"][0]["status"] == "Unklar"
    c.append(type(c[0])(**capture(table((1, 30, 5)), 3)))
    r = evaluate(p)["rows"][0]
    assert r["status"] == "Anderes VLAN" and r["cumulative"] == "Ja"
    assert "Gi5" in r["history"] and "Gi1" in r["history"]


def test_50k():
    raw = "\n".join(f"020000{x:06x}" for x in range(50_000))
    r = evaluate(plan(switch("A", False, raw), switch("B", True, raw)))
    assert r["counts"] == {"Vorhanden": 50_000}
    assert r["rows"][0]["mac"] == "02:00:00:00:00:00"
    assert r["rows"][-1]["mac"] == "02:00:00:00:C3:4F"


def test_persistence_and_closure(cfg):
    old = table((1, 10, 1), (2, 10, 2))
    new = table((1, 10, 1))
    p = plan(switch("A", False, old), switch("B", True, new))
    c = p.switches[0].captures[0]
    c.excluded = ["Gi9"]
    with make_client(cfg) as client:
        assert client.post(API + "/plans", json=p.model_dump(mode="json")).status_code == 422
        c.accepted = True
        saved = client.post(API + "/plans", json=p.model_dump(mode="json")).json()
        backup = client.post("/api/backups", json={}).json()["name"]
    with make_client(cfg) as client:
        url = API + "/plans/1"
        assert client.get(url).json() == saved
        body = deepcopy(saved["plan"])
        close = url + "?revision=1&close=true"
        assert client.put(close, json=body).status_code == 409
        closed = client.put(close + "&confirm=true", json=body).json()
        assert closed["status"] == "closed" and client.get(url).json() == closed
        assert client.put(url + "?revision=2", json=body).status_code == 409
        assert client.post(url + "/reopen?revision=2", json={}).json()["status"] == "active"
        assert client.put(url + "?revision=1", json=body).status_code == 409
        body["switches"][0]["captures"].clear()
        assert client.put(url + "?revision=3", json=body).status_code == 409
        assert client.post("/api/backups/restore", json={"name": backup}).status_code == 200
        assert client.get(url).json() == saved


def test_customer_exports(client):
    image = io.BytesIO()
    Image.new("RGB", (40, 20)).save(image, format="PNG")
    logo = "data:image/png;base64," + base64.b64encode(image.getvalue()).decode()
    p = plan(
        switch("A", False, "RAW_SENTINEL#\n" + table((1, 10, 1), (2, 10, 2))),
        switch("B", True, table((1, 10, 1))),
        name="=1+1",
        notes="PRIVATE",
        reviews={
            "00:11:22:33:44:02|10": {"comment": "PUBLIC", "note": "PRIVATE", "state": "Geklärt"}
        },
    )
    for branding in ("", logo):
        p.brand.logo = branding
        body = p.model_dump(mode="json")
        xlsx = client.post(API + "/export", json=body)
        wb = openpyxl.load_workbook(io.BytesIO(xlsx.content))
        assert "Erfassungen" in wb.sheetnames
        assert wb["Erfassungen"]["C1"].value == "Erfassungszeitpunkt (lokal)"
        assert "Vergleichsergebnisse" in wb.sheetnames
        assert bool(wb["Übersicht"]._images) == bool(branding)
        cells = [c for sheet in wb for row in sheet for c in row if c.value]
        values = str([c.value for c in cells])
        assert "PUBLIC" in values and "=1+1" in values
        assert all(c.data_type == "s" for c in cells)
        assert "RAW_SENTINEL" not in values and "PRIVATE" not in values
        pdf = client.post(API + "/export?print_view=true&appendix=false", json=body)
        assert "Erfassungen" in pdf.json()
        assert "Vergleichsergebnisse" not in pdf.json() and "PUBLIC" in pdf.text
        assert "RAW_SENTINEL" not in pdf.text and "PRIVATE" not in pdf.text
    assert client.get(API + "/plans").json() == []


def test_presence_only_is_symmetric():
    plain = "001122334401\n001122334402"
    full = table((1, 10, 1), (2, 20, 2))
    for old, new in ((plain, full), (full, plain)):
        result = evaluate(plan(switch("A", False, old), switch("B", True, new)))
        assert result["counts"] == {"Vorhanden": 2}
        assert all(not r["expected"] for r in result["rows"])


def test_a_new_finding_on_a_reviewed_client_needs_its_own_review():
    p = plan(switch("A", False, table((1, 10, 1))), switch("B", True, table((1, 20, 1))))
    first = evaluate(p)["rows"][0]

    p.reviews[first["key"]] = Review(state="Geklärt", comment="planned")
    assert evaluate(p)["unresolved"] == 0
    p.switches[-1].captures.append(Capture(**capture(table((1, 30, 1)), 1)))
    r = evaluate(p)
    assert r["unresolved"] == 1
    assert r["rows"][0]["state"] == "Offen"


def test_pending_or_incomplete_baseline_does_not_prove_new_clients():
    p = plan(switch("B", True, table((1, 10, 1))))
    assert evaluate(p)["counts"] == {"Unklar": 1}


def test_an_observation_in_the_wrong_vlan_still_has_a_first_seen_time():
    p = plan(switch("A", False, table((1, 10, 1))), switch("B", True, table((1, 20, 1))))
    row = evaluate(p)["rows"][0]
    assert row["first"] and row["cumulative"] == "Nein"


def test_conflicting_locations_and_multiple_vlans_are_not_a_clean_match():
    p = plan(
        switch("A", False, table((1, 10, 1))), switch("B", True, table((1, 10, 1), (1, 10, 2)))
    )
    row = evaluate(p)["rows"][0]
    assert row["status"] == "Unklar" and row["cumulative"] == "Unklar"
    p = plan(
        switch("A", False, table((1, 10, 1), (1, 20, 1))),
        switch("B", True, table((1, 10, 1), (1, 30, 1))),
    )
    assert evaluate(p)["counts"] == {"Korrekt": 1, "Anderes VLAN": 1}


def test_only_explicitly_trusted_origin_can_save_a_plan(client):
    response = client.post(
        API + "/plans",
        json={"name": "test"},
        headers={"Origin": "https://localhost:47800", "X-Forwarded-Proto": "https"},
    )
    assert response.status_code == 403
    assert client.get(API + "/plans").json() == []


def test_a_discarded_capture_stays_in_the_history_but_no_longer_counts():
    p = plan(switch("A", False, table((1, 10, 1))), switch("B", True, table((1, 10, 1))))
    later = p.switches[-1].captures
    later.append(Capture(**capture(table((1, 20, 1)), 1)))
    assert evaluate(p)["rows"][0]["status"] == "Anderes VLAN"
    later[-1].discarded = True
    report = evaluate(p)
    assert report["rows"][0]["status"] == "Korrekt"
    entry = next(h for h in report["history"] if h["discarded"])
    assert (entry["switch"], entry["capture"], entry["current"]) == (1, 1, False)
    p.switches[0].captures[0].discarded = True
    assert "A · Erfassung ausstehend" in evaluate(p)["warnings"]


def test_rows_name_the_switches_that_saw_them():
    p = plan(
        switch("A/1", False, table((1, 10, 1))),
        switch("A", False, table((2, 10, 1))),
        switch("Neu", True, table((1, 10, 1), (2, 10, 2))),
    )
    rows = evaluate(p)["rows"]
    assert [r["switches"] for r in rows] == [["A/1", "Neu"], ["A", "Neu"]]


def test_only_the_discarded_flag_of_a_saved_capture_may_change(client):
    p = plan(switch("A", False, table((1, 10, 1))), switch("B", True, table((1, 10, 1))))
    saved = client.post(API + "/plans", json=p.model_dump(mode="json")).json()
    url = API + f"/plans/{saved['id']}?revision="
    body = deepcopy(saved["plan"])
    body["switches"][1]["captures"][0]["discarded"] = True
    response = client.put(url + "1", json=body)
    assert response.status_code == 200
    assert response.json()["report"]["warnings"] == ["B · Erfassung ausstehend"]
    body["switches"][1]["captures"][0]["discarded"] = False
    assert client.put(url + "2", json=body).status_code == 200
    body["switches"][1]["captures"][0]["raw"] = table((1, 20, 1))
    assert client.put(url + "3", json=body).status_code == 409
