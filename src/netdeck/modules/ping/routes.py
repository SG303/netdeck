"""HTTP API of the ping monitor under /api/m/ping/."""

from __future__ import annotations

import asyncio
import re
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from netdeck.modules.ping.monitor import DOWN_AFTER_MISSES, PingService
from netdeck.modules.ping.parse import (
    MAX_ACTIVE_TARGETS,
    MAX_TARGETS_PER_SESSION,
    ParseError,
    ParseResult,
    parse,
)
from netdeck.modules.ping.report import (
    BACK,
    BEFORE,
    MISSING,
    OPEN,
    PREP_DOWN,
    PREP_OPEN,
    PREP_UP,
    build_report,
    now_iso,
)

router = APIRouter(prefix="/api/m/ping")

TIMEOUT_MS = 1000
ROUNDS_BEFORE_BASELINE = DOWN_AFTER_MISSES


def service(request: Request) -> PingService:
    return request.app.state.services["ping"]


Svc = Annotated[PingService, Depends(service)]


class Source(BaseModel):
    format: Literal["paste", "csv", "sshawk"]
    content: str = Field(max_length=1_000_000)


class ParseRequest(Source):
    session_id: int | None = None


class CreateSession(Source):
    name: str = Field(min_length=1, max_length=120)
    customer: str = Field(default="", max_length=120)
    interval_s: int = Field(default=1, ge=1, le=60)
    sound: bool = False
    notify: bool = False
    accept_skips: bool = False


class AddTargets(Source):
    accept_skips: bool = False


class PatchSession(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    customer: str | None = Field(default=None, max_length=120)
    sound: bool | None = None
    notify: bool | None = None


def _clean(text: str) -> str:
    return re.sub(r"[\x00-\x1f\x7f]", "", text).strip()


def _existing_keys(svc: PingService, session_id: int) -> set[tuple[str, int | None]]:
    rows = svc.core.db.query(
        "SELECT address, port FROM ping_targets WHERE session_id = ?", (session_id,)
    )
    return {(r["address"].lower(), r["port"]) for r in rows}


def _parse(source: Source, existing: set | None = None) -> ParseResult:
    try:
        return parse(source.format, source.content, existing)
    except ParseError as exc:
        raise HTTPException(422, str(exc)) from exc


def _check_limits(svc: PingService, adding: int, in_session: int = 0) -> None:
    if in_session + adding > MAX_TARGETS_PER_SESSION:
        raise HTTPException(
            422,
            f"Eine Sitzung kann höchstens {MAX_TARGETS_PER_SESSION} Ziele haben "
            f"({in_session + adding} angefragt).",
        )
    active = svc.active_targets()
    if active + adding > MAX_ACTIVE_TARGETS:
        raise HTTPException(
            422,
            f"Es können höchstens {MAX_ACTIVE_TARGETS} Ziele gleichzeitig überwacht werden; "
            f"{active} sind aktiv. Schliesse eine Sitzung ab oder entferne Ziele.",
        )


def _check_skips(result: ParseResult, accept: bool) -> None:
    if not result.targets:
        raise HTTPException(422, "Keine gültigen Ziele.")
    if (result.invalid or result.duplicates) and not accept:
        raise HTTPException(
            422, "Ungültige oder doppelte Zeilen müssen ausdrücklich ausgelassen werden."
        )


def _session_row(svc: PingService, session_id: int) -> dict:
    row = svc.core.db.query_one("SELECT * FROM ping_sessions WHERE id = ?", (session_id,))
    if row is None:
        raise HTTPException(404, "Sitzung nicht gefunden.")
    return dict(row)


def _load(svc: PingService, session_id: int):
    with svc.core.db.read() as conn:
        row = conn.execute("SELECT * FROM ping_sessions WHERE id = ?", (session_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Sitzung nicht gefunden.")
        session = dict(row)
        targets = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM ping_targets WHERE session_id = ? ORDER BY position", (session_id,)
            )
        ]
        events = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM ping_events WHERE session_id = ? ORDER BY ts, id", (session_id,)
            )
        ]
    return session, targets, events, build_report(session, targets, events)


def _summary(svc: PingService, session: dict) -> dict:
    counts = svc.closed_counts.get(session["id"])
    if counts is None:
        counts = _counts(_load(svc, session["id"])[3])
        if session["status"] == "closed":
            svc.closed_counts[session["id"]] = counts
    return {**_session_public(svc, session), "counts": counts}


def _session_public(svc: PingService, session: dict) -> dict:
    runtime = svc.runtime(session["id"])
    return {
        "id": session["id"],
        "name": session["name"],
        "customer": session["customer"],
        "status": session["status"],
        "interval_s": session["interval_s"],
        "timeout_ms": session["timeout_ms"],
        "created_at": session["created_at"],
        "baseline_at": session["baseline_at"],
        "closed_at": session["closed_at"],
        "exported_at": session["exported_at"],
        "last_measurement": session["heartbeat_at"],
        "sound": bool(session["sound"]),
        "notify": bool(session["notify"]),
        "rounds": runtime["rounds"],
        "rounds_needed": ROUNDS_BEFORE_BASELINE,
    }


def _counts(report) -> dict:
    groups = (MISSING, BACK, BEFORE, OPEN, PREP_UP, PREP_DOWN, PREP_OPEN)
    counts = {g: report.count(g) for g in groups}
    counts["targets"] = len(report.targets)
    counts["gaps"] = len(report.gaps)
    counts["gap_seconds"] = round(sum(g.seconds for g in report.gaps))
    return counts


@router.get("/summary")
async def summary(svc: Svc) -> dict:
    rows = svc.core.db.query(
        "SELECT * FROM ping_sessions ORDER BY "
        "CASE status WHEN 'running' THEN 0 WHEN 'prep' THEN 1 ELSE 2 END, "
        "COALESCE(closed_at, created_at) DESC"
    )
    return {
        "active_targets": svc.active_targets(),
        "max_active_targets": MAX_ACTIVE_TARGETS,
        "max_targets_per_session": MAX_TARGETS_PER_SESSION,
        "sessions": [_summary(svc, dict(r)) for r in rows],
    }


@router.post("/parse")
async def parse_preview(body: ParseRequest, svc: Svc) -> dict:
    existing = _existing_keys(svc, body.session_id) if body.session_id else None
    return _parse(body, existing).as_dict()


@router.post("/sessions", status_code=201)
async def create_session(body: CreateSession, svc: Svc) -> dict:
    result = _parse(body)
    _check_skips(result, body.accept_skips)
    _check_limits(svc, len(result.targets))
    now = now_iso()
    with svc.core.db.write() as conn:
        cur = conn.execute(
            "INSERT INTO ping_sessions (name, customer, interval_s, timeout_ms, status, "
            "created_at, heartbeat_at, sound, notify) VALUES (?, ?, ?, ?, 'prep', ?, ?, ?, ?)",
            (
                _clean(body.name),
                _clean(body.customer),
                body.interval_s,
                TIMEOUT_MS,
                now,
                now,
                int(body.sound),
                int(body.notify),
            ),
        )
        session_id = cur.lastrowid
        _insert_targets(conn, session_id, result, now, after_baseline=False)
    svc.start_session(session_id)
    svc.core.broker.publish("ping.sessions", {"session": session_id})
    return {"id": session_id}


def _insert_targets(conn, session_id: int, result: ParseResult, now: str, after_baseline: bool):
    start = conn.execute(
        "SELECT COALESCE(MAX(position), 0) FROM ping_targets WHERE session_id = ?", (session_id,)
    ).fetchone()[0]
    conn.executemany(
        "INSERT INTO ping_targets (session_id, position, name, address, port, added_at, "
        "added_after_baseline) VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (session_id, start + i, t.name, t.address, t.port, now, int(after_baseline))
            for i, t in enumerate(result.targets, start=1)
        ],
    )


@router.get("/sessions/{session_id}")
async def get_session(session_id: int, svc: Svc) -> dict:
    session, _, events, report = _load(svc, session_id)
    runtime = svc.runtime(session_id)["targets"]
    targets = []
    for view in report.targets:
        item = view.as_dict()
        item["runtime"] = runtime.get(view.id)
        targets.append(item)
    return {
        "session": _session_public(svc, session),
        "counts": _counts(report),
        "targets": targets,
        "gaps": [g.as_dict() for g in report.gaps],
        "events": [
            {
                "id": e["id"],
                "kind": e["kind"],
                "ts": e["ts"],
                "end_ts": e["end_ts"],
                "target_id": e["target_id"],
                "old_state": e["old_state"],
                "new_state": e["new_state"],
                "detail": e["detail"],
            }
            for e in events
        ],
        "timeline": {
            "baseline_up": report.baseline_up,
            "points": report.timeline,
            "end": session["closed_at"] or now_iso(),
        },
    }


@router.patch("/sessions/{session_id}")
async def patch_session(session_id: int, body: PatchSession, svc: Svc) -> dict:
    _session_row(svc, session_id)
    updates = {}
    if body.name is not None:
        updates["name"] = _clean(body.name)
    if body.customer is not None:
        updates["customer"] = _clean(body.customer)
    if body.sound is not None:
        updates["sound"] = int(body.sound)
    if body.notify is not None:
        updates["notify"] = int(body.notify)
    if updates:
        sets = ", ".join(f"{k} = ?" for k in updates)
        with svc.core.db.write() as conn:
            conn.execute(
                f"UPDATE ping_sessions SET {sets} WHERE id = ?", (*updates.values(), session_id)
            )
    svc.core.broker.publish("ping.sessions", {"session": session_id})
    return {"ok": True}


@router.post("/sessions/{session_id}/targets")
async def add_targets(session_id: int, body: AddTargets, svc: Svc) -> dict:
    session = _session_row(svc, session_id)
    if session["status"] == "closed":
        raise HTTPException(409, "Die Sitzung ist abgeschlossen.")
    existing = _existing_keys(svc, session_id)
    result = _parse(body, existing)
    _check_skips(result, body.accept_skips)
    _check_limits(svc, len(result.targets), len(existing))
    now = now_iso()
    with svc.core.db.write() as conn:
        _insert_targets(
            conn, session_id, result, now, after_baseline=session["baseline_at"] is not None
        )
        conn.execute(
            "INSERT INTO ping_events (session_id, kind, ts, detail) VALUES (?, 'added', ?, ?)",
            (session_id, now, f"{len(result.targets)} Ziele"),
        )
    runner = svc.runners.get(session_id)
    if runner:
        svc.load_targets(runner)
    svc.core.broker.publish("ping.changed", {"session": session_id})
    return {"added": len(result.targets)}


@router.post("/sessions/{session_id}/baseline")
async def baseline(session_id: int, svc: Svc) -> dict:
    session = _session_row(svc, session_id)
    if session["baseline_at"]:
        raise HTTPException(409, "Die Ausgangslage ist schon festgehalten.")
    if session["status"] == "closed":
        raise HTTPException(409, "Die Sitzung ist abgeschlossen.")
    if svc.runtime(session_id)["rounds"] < ROUNDS_BEFORE_BASELINE:
        raise HTTPException(409, "Erst nach drei Messrunden möglich.")
    at = svc.capture_baseline(session_id)
    svc.core.broker.publish("ping.sessions", {"session": session_id})
    return {"baseline_at": at}


@router.post("/sessions/{session_id}/close")
async def close_session(session_id: int, svc: Svc) -> dict:
    session = _session_row(svc, session_id)
    if session["status"] == "closed":
        return {"closed_at": session["closed_at"]}
    await svc.stop_session(session_id)
    now = now_iso()
    with svc.core.db.write() as conn:
        conn.execute(
            "UPDATE ping_sessions SET status = 'closed', closed_at = ?, heartbeat_at = ? "
            "WHERE id = ?",
            (now, now, session_id),
        )
        conn.execute(
            "INSERT INTO ping_events (session_id, kind, ts) VALUES (?, 'closed', ?)",
            (session_id, now),
        )
    svc.core.broker.publish("ping.sessions", {"session": session_id})
    return {"closed_at": now}


@router.delete("/sessions/{session_id}")
async def delete_session(session_id: int, svc: Svc) -> dict:
    _session_row(svc, session_id)
    await svc.stop_session(session_id)
    with svc.core.db.write() as conn:
        conn.execute("DELETE FROM ping_sessions WHERE id = ?", (session_id,))
    svc.closed_counts.pop(session_id, None)
    svc.core.broker.publish("ping.sessions", {"session": session_id, "deleted": True})
    return {"ok": True}


@router.post("/sessions/{session_id}/export")
async def export(session_id: int, svc: Svc) -> Response:
    from netdeck.modules.ping.export import build_workbook  # loads openpyxl

    session, _, events, report = _load(svc, session_id)
    data = await asyncio.to_thread(build_workbook, session, report, events)
    with svc.core.db.write() as conn:
        conn.execute(
            "UPDATE ping_sessions SET exported_at = ? WHERE id = ?", (now_iso(), session_id)
        )
    svc.core.broker.publish("ping.sessions", {"session": session_id})
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", session["name"]).strip("-") or "sitzung"
    return Response(
        data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"content-disposition": f'attachment; filename="netdeck-{safe}.xlsx"'},
    )
