from netdeck.modules.ping.report import BACK, BEFORE, MISSING, OPEN, build_report

T0 = "2026-01-01T10:00:00.000+00:00"
BASE = "2026-01-01T10:05:00.000+00:00"


def ts(minute: int) -> str:
    return f"2026-01-01T10:{minute:02d}:00.000+00:00"


def target(id, state, since, baseline_state, baseline_at=BASE, new=False):
    return {
        "id": id,
        "name": f"t{id}",
        "address": f"192.0.2.{id}",
        "port": None,
        "resolved_ip": None,
        "state": state,
        "state_since": since,
        "baseline_state": baseline_state,
        "baseline_at": baseline_at,
        "added_after_baseline": int(new),
    }


def ev(target_id, at, old, new):
    return {
        "kind": "state",
        "target_id": target_id,
        "ts": at,
        "old_state": old,
        "new_state": new,
        "end_ts": None,
        "detail": "",
    }


def gap(start, end):
    return {
        "kind": "gap",
        "target_id": None,
        "ts": start,
        "end_ts": end,
        "old_state": None,
        "new_state": None,
        "detail": "sleep",
    }


def test_groups_back_since_and_downtime_without_gaps():
    session = {"baseline_at": BASE, "closed_at": ts(40)}
    targets = [
        target(1, "down", ts(10), "up"),  # missing since 10:10
        target(2, "up", ts(20), "up"),  # was down 10:10-10:20 -> back
        target(3, "down", ts(1), "down"),  # never reachable
        target(4, "up", ts(1), "up"),  # never down
        target(5, "pending", None, None, None, new=True),  # added after the baseline
    ]
    events = [
        ev(1, ts(1), "pending", "up"),
        ev(2, ts(1), "pending", "up"),
        ev(3, ts(1), "pending", "down"),
        ev(4, ts(1), "pending", "up"),
        ev(1, ts(10), "up", "down"),
        ev(2, ts(10), "up", "down"),
        ev(2, ts(20), "down", "up"),
        gap(ts(12), ts(14)),
    ]
    report = build_report(session, targets, events)
    by_id = {t.id: t for t in report.targets}
    assert [by_id[i].group for i in (1, 2, 3, 4, 5)] == [MISSING, BACK, BEFORE, BACK, OPEN]
    assert by_id[1].down_since == ts(10)
    assert by_id[1].downtime_s == 30 * 60 - 2 * 60  # until closing, minus the gap
    assert by_id[2].back_since == ts(20)
    assert by_id[2].downtime_s == 10 * 60 - 2 * 60
    assert by_id[4].back_since is None and by_id[4].downtime_s == 0
    assert report.gaps[0].seconds == 120
    assert report.baseline_up == 3
    assert report.timeline == [(BASE, 3), (ts(10), 1), (ts(20), 2)]


def test_preparation_groups():
    session = {"baseline_at": None, "closed_at": None}
    targets = [
        target(1, "up", T0, None, None),
        target(2, "down", T0, None, None),
        target(3, "pending", None, None, None),
    ]
    report = build_report(session, targets, [])
    assert [t.group for t in report.targets] == ["prep_up", "prep_down", "prep_open"]
