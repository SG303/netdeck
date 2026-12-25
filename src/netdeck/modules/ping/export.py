"""Excel protocol with three sheets: Übersicht, Ziele, Ereignisse.

Every cell is written as text, never as a formula, so imported names such
as "=cmd|..." cannot turn into formula injection.
"""

from __future__ import annotations

import io
from datetime import datetime

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font
from openpyxl.worksheet._write_only import WriteOnlyWorksheet

from netdeck.modules.ping.report import BACK, BEFORE, MISSING, OPEN, SessionReport, parse_ts

STATE_DE = {"up": "erreichbar", "down": "nicht erreichbar", "pending": "noch offen", None: ""}
GAP_DE = {
    "restart": "netdeck lief nicht",
    "sleep": "Laptop im Ruhezustand oder netdeck angehalten",
}
BOLD = Font(bold=True)


def local(ts: str | None) -> str:
    if not ts:
        return ""
    return parse_ts(ts).astimezone().strftime("%d.%m.%Y %H:%M:%S")


def utc(ts: str | None) -> str:
    if not ts:
        return ""
    return parse_ts(ts).strftime("%Y-%m-%d %H:%M:%SZ")


def duration(seconds: float) -> str:
    seconds = int(round(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours} h {minutes} min"
    if minutes:
        return f"{minutes} min {secs} s"
    return f"{secs} s"


def _append(
    ws: WriteOnlyWorksheet, values: list, *, bold: bool = False, bold_first: bool = False
) -> None:
    cells = []
    for col, value in enumerate(values, start=1):
        cell = WriteOnlyCell(ws, value="" if value is None else str(value))
        cell.data_type = "s"  # text, never a formula
        if bold or (bold_first and col == 1):
            cell.font = BOLD
        cells.append(cell)
    ws.append(cells)


def build_workbook(session: dict, report: SessionReport, events: list[dict]) -> bytes:
    wb = Workbook(write_only=True)
    overview = wb.create_sheet("Übersicht")
    overview.column_dimensions["A"].width = 30
    overview.column_dimensions["B"].width = 70
    targets_by_id = {t.id: t for t in report.targets}
    methods = sorted({t.method for t in report.targets})
    rows: list[list] = [
        ["Sitzung", session["name"]],
        ["Kunde", session["customer"]],
        ["Ausgangslage", local(session["baseline_at"]) or "nicht festgehalten"],
        ["Ausgangslage (UTC)", utc(session["baseline_at"])],
        ["Gestartet", local(session["created_at"])],
        ["Abgeschlossen", local(session["closed_at"])],
        ["Intervall", f"{session['interval_s']} s, Timeout {session['timeout_ms'] // 1000} s"],
        ["Methoden", ", ".join(methods)],
        ["Ziele", len(report.targets)],
        ["Fehlt noch", report.count(MISSING)],
        ["Wieder da", report.count(BACK)],
        ["Schon vorher nicht erreichbar", report.count(BEFORE)],
        ["Noch offen", report.count(OPEN)],
        ["Messlücken", len(report.gaps)],
    ]
    for gap in report.gaps:
        rows.append(
            [
                "Lücke",
                f"{local(gap.start)} bis {local(gap.end)} ({duration(gap.seconds)}), "
                f"{GAP_DE.get(gap.reason, gap.reason)}",
            ]
        )
    rows.append(["Exportiert", datetime.now().astimezone().strftime("%d.%m.%Y %H:%M:%S")])
    for row in rows:
        _append(overview, row, bold_first=True)

    sheet = wb.create_sheet("Ziele")
    for col, width in zip("ABCDEFGHIJ", (28, 22, 16, 10, 20, 18, 20, 22, 16, 12), strict=True):
        sheet.column_dimensions[col].width = width
    _append(
        sheet,
        [
            "Name",
            "Adresse",
            "Aufgelöste IP",
            "Methode",
            "Zustand Ausgangslage",
            "Zustand aktuell",
            "Wieder da seit",
            "Wieder da seit (UTC)",
            "Ausfallzeit total",
            "Neu nach Ausgangslage",
        ],
        bold=True,
    )
    for t in report.targets:
        _append(
            sheet,
            [
                t.name,
                t.address,
                t.resolved_ip or "",
                t.method,
                STATE_DE.get(t.baseline_state, ""),
                STATE_DE.get(t.state, t.state),
                local(t.back_since),
                utc(t.back_since),
                duration(t.downtime_s) if t.baseline_state == "up" else "",
                "ja" if t.is_new else "",
            ],
        )

    log = wb.create_sheet("Ereignisse")
    for col, width in zip("ABCDEF", (20, 22, 28, 22, 34, 60), strict=True):
        log.column_dimensions[col].width = width
    _append(log, ["Zeit", "Zeit (UTC)", "Ziel", "Adresse", "Ereignis", "Details"], bold=True)
    for e in events:
        target = targets_by_id.get(e["target_id"]) if e["target_id"] else None
        name = target.name if target else ""
        address = target.address if target else ""
        if e["kind"] == "state":
            what = f"{STATE_DE.get(e['old_state'], '')} → {STATE_DE.get(e['new_state'], '')}"
            detail = "erster Zustand" if e["old_state"] == "pending" else ""
            _append(log, [local(e["ts"]), utc(e["ts"]), name, address, what, detail])
        elif e["kind"] == "gap":
            end = e["end_ts"] or ""
            _append(
                log,
                [
                    local(e["ts"]),
                    utc(e["ts"]),
                    "",
                    "",
                    "nicht gemessen",
                    f"bis {local(end)} ({utc(end)}), {GAP_DE.get(e['detail'], e['detail'])}",
                ],
            )
        elif e["kind"] == "baseline":
            _append(log, [local(e["ts"]), utc(e["ts"]), "", "", "Ausgangslage festgehalten", ""])
        elif e["kind"] == "closed":
            _append(log, [local(e["ts"]), utc(e["ts"]), "", "", "Sitzung abgeschlossen", ""])
        elif e["kind"] == "added":
            _append(log, [local(e["ts"]), utc(e["ts"]), "", "", "Ziele hinzugefügt", e["detail"]])

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
