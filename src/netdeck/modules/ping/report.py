"""Derived views of a session: groups, outage times, downtime, gaps, timeline.

Pure functions over database rows, shared by the API and the Excel export.
Timestamps are UTC ISO strings; the client formats them in local time.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def parse_ts(value: str) -> datetime:
    return datetime.fromisoformat(value)


def seconds_between(start: str, end: str) -> float:
    return max(0.0, (parse_ts(end) - parse_ts(start)).total_seconds())


@dataclass
class TargetView:
    id: int
    name: str
    address: str
    port: int | None
    resolved_ip: str | None
    state: str
    state_since: str | None
    baseline_state: str | None
    baseline_at: str | None
    is_new: bool
    group: str = ""
    down_since: str | None = None
    back_since: str | None = None
    downtime_s: float = 0.0
    outages: int = 0

    @property
    def method(self) -> str:
        return f"TCP {self.port}" if self.port else "ICMP"

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "address": self.address,
            "port": self.port,
            "method": self.method,
            "resolved_ip": self.resolved_ip,
            "state": self.state,
            "state_since": self.state_since,
            "baseline_state": self.baseline_state,
            "baseline_at": self.baseline_at,
            "is_new": self.is_new,
            "group": self.group,
            "down_since": self.down_since,
            "back_since": self.back_since,
            "downtime_s": round(self.downtime_s, 1),
            "outages": self.outages,
        }


@dataclass
class Gap:
    start: str
    end: str
    reason: str

    @property
    def seconds(self) -> float:
        return seconds_between(self.start, self.end)

    def as_dict(self) -> dict[str, Any]:
        return {
            "start": self.start,
            "end": self.end,
            "reason": self.reason,
            "seconds": self.seconds,
        }


@dataclass
class SessionReport:
    targets: list[TargetView]
    gaps: list[Gap]
    timeline: list[tuple[str, int]] = field(default_factory=list)
    baseline_up: int = 0

    def count(self, group: str) -> int:
        return sum(1 for t in self.targets if t.group == group)


# Groups after the baseline
MISSING = "missing"  # up at baseline, down now
BACK = "back"  # up at baseline, up now
BEFORE = "before"  # not reachable at baseline
OPEN = "open"  # added after the baseline and not decided yet
# Groups before the baseline (preparation)
PREP_DOWN = "prep_down"
PREP_OPEN = "prep_open"
PREP_UP = "prep_up"


def build_report(session: dict, targets: list[dict], events: list[dict]) -> SessionReport:
    end = session.get("closed_at") or now_iso()
    gaps = [Gap(e["ts"], e["end_ts"] or end, e["detail"]) for e in events if e["kind"] == "gap"]
    by_target: dict[int, list[dict]] = defaultdict(list)
    for e in events:
        if e["kind"] == "state" and e["target_id"] is not None:
            by_target[e["target_id"]].append(e)

    views = []
    for t in targets:
        view = TargetView(
            id=t["id"],
            name=t["name"],
            address=t["address"],
            port=t["port"],
            resolved_ip=t["resolved_ip"],
            state=t["state"],
            state_since=t["state_since"],
            baseline_state=t["baseline_state"],
            baseline_at=t["baseline_at"],
            is_new=bool(t["added_after_baseline"]),
        )
        _outages(view, by_target.get(t["id"], []), gaps, end)
        view.group = _group(session, view)
        views.append(view)

    report = SessionReport(targets=views, gaps=gaps)
    if session.get("baseline_at"):
        report.timeline, report.baseline_up = _timeline(views, by_target, session["baseline_at"])
    return report


def _group(session: dict, t: TargetView) -> str:
    if not session.get("baseline_at"):
        return {"up": PREP_UP, "down": PREP_DOWN}.get(t.state, PREP_OPEN)
    if t.baseline_state is None:
        return OPEN
    if t.baseline_state != "up":
        return BEFORE
    return MISSING if t.state == "down" else BACK


def _outages(view: TargetView, events: list[dict], gaps: list[Gap], end: str) -> None:
    """Down since, back since and total downtime after the target's baseline."""
    if view.state == "down":
        view.down_since = view.state_since
    if not view.baseline_at:
        return
    down_start: str | None = None
    went_down = False
    for e in events:
        if e["ts"] < view.baseline_at:
            continue
        if e["new_state"] == "down" and down_start is None:
            down_start = e["ts"]
            went_down = True
            view.outages += 1
        elif e["new_state"] == "up" and down_start is not None:
            view.downtime_s += _without_gaps(down_start, e["ts"], gaps)
            down_start = None
    if down_start is not None:
        view.downtime_s += _without_gaps(down_start, end, gaps)
    if view.state == "up" and went_down:
        view.back_since = view.state_since


def _without_gaps(start: str, end: str, gaps: list[Gap]) -> float:
    total = seconds_between(start, end)
    for gap in gaps:
        lo, hi = max(start, gap.start), min(end, gap.end)
        if lo < hi:
            total -= seconds_between(lo, hi)
    return max(0.0, total)


def _timeline(
    views: list[TargetView], by_target: dict[int, list[dict]], baseline_at: str
) -> tuple[list[tuple[str, int]], int]:
    """Steps of "baseline-reachable targets reachable now" after the baseline."""
    changes: list[tuple[str, int]] = []
    total = 0
    for v in views:
        if v.baseline_state != "up" or not v.baseline_at:
            continue
        total += 1
        changes.append((max(v.baseline_at, baseline_at), +1))
        for e in by_target.get(v.id, []):
            if e["ts"] <= v.baseline_at:
                continue
            if e["new_state"] == "down" and e["old_state"] == "up":
                changes.append((e["ts"], -1))
            elif e["new_state"] == "up" and e["old_state"] == "down":
                changes.append((e["ts"], +1))
    changes.sort()
    points: list[tuple[str, int]] = []
    count = 0
    for ts, delta in changes:
        count += delta
        if points and points[-1][0] == ts:
            points[-1] = (ts, count)
        else:
            points.append((ts, count))
    return points, total
