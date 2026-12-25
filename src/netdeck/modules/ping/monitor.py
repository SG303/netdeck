"""The ping scheduler: persistent sessions probed in rounds.

Sessions are desired state, not jobs: every session that is not closed is
monitored while netdeck runs, and resumes after a restart. Only state
transitions, the initial state of each target, heartbeats and gaps are
written to the database. Periods without measurement (netdeck not running,
laptop asleep) become "gap" events and never count as up or down.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import socket
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from netdeck.core import Core
from netdeck.modules.ping import probe
from netdeck.modules.ping.parse import is_hostname
from netdeck.modules.ping.report import now_iso

log = logging.getLogger(__name__)

DOWN_AFTER_MISSES = 3
RESOLVE_EVERY_S = 60
HEARTBEAT_EVERY_S = 5
# A pause of the scheduler longer than this is recorded as a gap.
GAP_THRESHOLD_S = 10
ICMP_THREADS = 256


class Tracker:
    """Down after three consecutive misses, up on the first reply."""

    def __init__(self, state: str = "pending") -> None:
        self.state = state
        self.misses = 0

    def observe(self, replied: bool) -> str | None:
        """Record one probe result; returns the new state if it changed."""
        if replied:
            self.misses = 0
            if self.state != "up":
                self.state = "up"
                return "up"
            return None
        self.misses += 1
        if self.misses >= DOWN_AFTER_MISSES and self.state != "down":
            self.state = "down"
            return "down"
        return None

    def reset(self) -> None:
        """After a gap the miss counter starts again."""
        self.misses = 0


@dataclass
class TargetRuntime:
    id: int
    name: str
    address: str
    port: int | None
    tracker: Tracker
    baseline_state: str | None
    ip: str | None = None
    resolved_ip: str | None = None
    resolved_at: float = 0.0
    resolve_error: str = ""
    rtt_ms: float | None = None
    probes: int = 0
    replies: int = 0


@dataclass
class SessionRunner:
    id: int
    interval_s: int
    timeout_s: float
    has_baseline: bool
    targets: dict[int, TargetRuntime] = field(default_factory=dict)
    rounds: int = 0
    epoch: int = 0
    task: asyncio.Task | None = None


class PingService:
    def __init__(self, core: Core) -> None:
        self.core = core
        self.runners: dict[int, SessionRunner] = {}
        # Closed sessions never change, so their counts are computed once.
        self.closed_counts: dict[int, dict] = {}
        self._executor: ThreadPoolExecutor | None = None
        self._supervisor: asyncio.Task | None = None
        self._last_tick = 0.0
        self._probe = probe.icmp_probe
        self._tcp_probe = probe.tcp_probe

    # Lifecycle ------------------------------------------------------------------

    async def start(self) -> None:
        now = now_iso()
        rows = self.core.db.query(
            "SELECT id, heartbeat_at FROM ping_sessions WHERE status != 'closed'"
        )
        with self.core.db.write() as conn:
            for row in rows:
                if row["heartbeat_at"]:
                    conn.execute(
                        "INSERT INTO ping_events (session_id, kind, ts, end_ts, detail) "
                        "VALUES (?, 'gap', ?, ?, 'restart')",
                        (row["id"], row["heartbeat_at"], now),
                    )
                conn.execute(
                    "UPDATE ping_sessions SET heartbeat_at = ? WHERE id = ?", (now, row["id"])
                )
        for row in rows:
            self.start_session(row["id"])
        self._last_tick = time.time()
        self._supervisor = asyncio.create_task(self._supervise(), name="ping-supervisor")

    def _ensure_executor(self) -> ThreadPoolExecutor:
        if self._executor is None:
            self._executor = ThreadPoolExecutor(ICMP_THREADS, thread_name_prefix="icmp")
        return self._executor

    def _release_executor(self) -> None:
        if self._executor is not None:
            self._executor.shutdown(wait=False, cancel_futures=True)
            self._executor = None

    async def stop(self) -> None:
        if self._supervisor:
            self._supervisor.cancel()
        for runner in list(self.runners.values()):
            await self._cancel(runner)
        self._write_heartbeats()
        self.runners.clear()
        self._release_executor()

    async def _cancel(self, runner: SessionRunner) -> None:
        if runner.task:
            runner.task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await runner.task

    def start_session(self, session_id: int) -> None:
        session = self.core.db.query_one("SELECT * FROM ping_sessions WHERE id = ?", (session_id,))
        if session is None or session["status"] == "closed":
            return
        runner = SessionRunner(
            id=session_id,
            interval_s=session["interval_s"],
            timeout_s=session["timeout_ms"] / 1000,
            has_baseline=session["baseline_at"] is not None,
        )
        self._ensure_executor()
        self.runners[session_id] = runner
        self.load_targets(runner)
        runner.task = asyncio.create_task(self._run(runner), name=f"ping-session-{session_id}")

    def load_targets(self, runner: SessionRunner) -> None:
        rows = self.core.db.query(
            "SELECT id, name, address, port, state, baseline_state, resolved_ip "
            "FROM ping_targets WHERE session_id = ?",
            (runner.id,),
        )
        for row in rows:
            if row["id"] in runner.targets:
                continue
            target = TargetRuntime(
                id=row["id"],
                name=row["name"] or row["address"],
                address=row["address"],
                port=row["port"],
                tracker=Tracker(row["state"]),
                baseline_state=row["baseline_state"],
                resolved_ip=row["resolved_ip"],
            )
            if not is_hostname(row["address"]):
                target.ip = row["address"]
            runner.targets[target.id] = target

    async def stop_session(self, session_id: int) -> None:
        runner = self.runners.pop(session_id, None)
        if runner:
            await self._cancel(runner)
        if not self.runners:
            self._release_executor()

    # Supervisor: heartbeats and gap detection --------------------------------------

    async def _supervise(self) -> None:
        last_heartbeat = time.monotonic()
        while True:
            await asyncio.sleep(1)
            now = time.time()
            if now - self._last_tick > GAP_THRESHOLD_S:
                self.record_gap(self._last_tick, now)
            self._last_tick = now
            if time.monotonic() - last_heartbeat >= HEARTBEAT_EVERY_S:
                last_heartbeat = time.monotonic()
                self._write_heartbeats()

    def record_gap(self, start: float, end: float, reason: str = "sleep") -> None:
        from datetime import UTC, datetime

        start_iso = datetime.fromtimestamp(start, UTC).isoformat(timespec="milliseconds")
        end_iso = datetime.fromtimestamp(end, UTC).isoformat(timespec="milliseconds")
        log.info("Monitoring gap from %s to %s (%s)", start_iso, end_iso, reason)
        with self.core.db.write() as conn:
            for runner in self.runners.values():
                runner.epoch += 1
                for target in runner.targets.values():
                    target.tracker.reset()
                conn.execute(
                    "INSERT INTO ping_events (session_id, kind, ts, end_ts, detail) "
                    "VALUES (?, 'gap', ?, ?, ?)",
                    (runner.id, start_iso, end_iso, reason),
                )
        for runner in self.runners.values():
            self.core.broker.publish("ping.changed", {"session": runner.id, "gap": True})

    def _write_heartbeats(self) -> None:
        if not self.runners:
            return
        now = now_iso()
        with self.core.db.write() as conn:
            conn.executemany(
                "UPDATE ping_sessions SET heartbeat_at = ? WHERE id = ?",
                [(now, sid) for sid in self.runners],
            )

    # Probing ----------------------------------------------------------------------

    async def _run(self, runner: SessionRunner) -> None:
        loop = asyncio.get_running_loop()
        while True:
            started = loop.time()
            epoch = runner.epoch
            try:
                await self._round(runner, epoch)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Probe round of session %s failed", runner.id)
            if epoch == runner.epoch:
                runner.rounds += 1
            self.core.broker.publish("ping.round", {"session": runner.id, "rounds": runner.rounds})
            await asyncio.sleep(max(0.0, runner.interval_s - (loop.time() - started)))

    async def _round(self, runner: SessionRunner, epoch: int) -> None:
        targets = list(runner.targets.values())
        await asyncio.gather(*(self._resolve(runner, t) for t in targets if is_hostname(t.address)))
        results = await asyncio.gather(*(self._probe_one(runner, t) for t in targets))
        if epoch != runner.epoch:
            return  # a gap happened while probing; these results are unreliable
        transitions = []
        for target, rtt in zip(targets, results, strict=True):
            target.probes += 1
            target.rtt_ms = rtt
            if rtt is not None:
                target.replies += 1
            old = target.tracker.state
            new = target.tracker.observe(rtt is not None)
            if new:
                transitions.append((target, old, new))
        if transitions:
            self._persist(runner, transitions)

    async def _probe_one(self, runner: SessionRunner, target: TargetRuntime) -> float | None:
        if not target.ip:
            return None
        if target.port:
            return await self._tcp_probe(target.ip, target.port, runner.timeout_s)
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            self._ensure_executor(), self._probe, target.ip, runner.timeout_s
        )

    async def _resolve(self, runner: SessionRunner, target: TargetRuntime) -> None:
        if target.ip and time.monotonic() - target.resolved_at < RESOLVE_EVERY_S:
            return
        target.resolved_at = time.monotonic()
        loop = asyncio.get_running_loop()
        try:
            infos = await asyncio.wait_for(
                loop.getaddrinfo(target.address, None, type=socket.SOCK_STREAM), 5
            )
            ip = infos[0][4][0]
            target.resolve_error = ""
        except OSError, TimeoutError, IndexError:
            target.resolve_error = "Name nicht auflösbar"
            target.ip = None
            return
        target.ip = ip
        if ip != target.resolved_ip:
            target.resolved_ip = ip
            with self.core.db.write() as conn:
                conn.execute(
                    "UPDATE ping_targets SET resolved_ip = ? WHERE id = ?", (ip, target.id)
                )

    def _persist(self, runner: SessionRunner, transitions: list) -> None:
        now = now_iso()
        changed = []
        with self.core.db.write() as conn:
            for target, old, new in transitions:
                updates = {"state": new, "state_since": now}
                if runner.has_baseline and target.baseline_state is None:
                    # Targets added after the baseline get their own baseline
                    # as soon as their first state is known.
                    target.baseline_state = new
                    updates.update(baseline_state=new, baseline_at=now)
                sets = ", ".join(f"{k} = ?" for k in updates)
                conn.execute(
                    f"UPDATE ping_targets SET {sets} WHERE id = ?", (*updates.values(), target.id)
                )
                conn.execute(
                    "INSERT INTO ping_events (session_id, target_id, kind, ts, old_state, "
                    "new_state) VALUES (?, ?, 'state', ?, ?, ?)",
                    (runner.id, target.id, now, old, new),
                )
                changed.append(
                    {
                        "target": target.id,
                        "name": target.name,
                        "old": old,
                        "state": new,
                        "baseline": target.baseline_state,
                    }
                )
        came_back = runner.has_baseline and any(
            t.baseline_state == "up" and old == "down" and new == "up"
            for t, old, new in transitions
        )
        missing = sum(
            1
            for t in runner.targets.values()
            if t.baseline_state == "up" and t.tracker.state == "down"
        )
        self.core.broker.publish(
            "ping.changed",
            {
                "session": runner.id,
                "transitions": changed,
                "back": came_back,
                "all_back": came_back and missing == 0,
            },
        )

    # Baseline --------------------------------------------------------------------

    def runtime(self, session_id: int) -> dict:
        runner = self.runners.get(session_id)
        if runner is None:
            return {"rounds": 0, "targets": {}}
        return {
            "rounds": runner.rounds,
            "targets": {
                t.id: {
                    "rtt_ms": None if t.rtt_ms is None else round(t.rtt_ms, 1),
                    "misses": t.tracker.misses,
                    "probes": t.probes,
                    "replies": t.replies,
                    "resolve_error": t.resolve_error,
                }
                for t in runner.targets.values()
            },
        }

    def capture_baseline(self, session_id: int) -> str:
        """Record which targets are reachable now; pending ones count as not reachable."""
        runner = self.runners.get(session_id)
        now = now_iso()
        with self.core.db.write() as conn:
            conn.execute(
                "UPDATE ping_targets SET baseline_state = CASE state WHEN 'up' THEN 'up' "
                "ELSE 'down' END, baseline_at = ? WHERE session_id = ?",
                (now, session_id),
            )
            conn.execute(
                "UPDATE ping_sessions SET baseline_at = ?, status = 'running' WHERE id = ?",
                (now, session_id),
            )
            conn.execute(
                "INSERT INTO ping_events (session_id, kind, ts) VALUES (?, 'baseline', ?)",
                (session_id, now),
            )
        if runner:
            runner.has_baseline = True
            for target in runner.targets.values():
                target.baseline_state = "up" if target.tracker.state == "up" else "down"
        return now

    def active_targets(self) -> int:
        row = self.core.db.query_one(
            "SELECT COUNT(*) AS n FROM ping_targets t JOIN ping_sessions s "
            "ON s.id = t.session_id WHERE s.status != 'closed'"
        )
        return row["n"] if row else 0
