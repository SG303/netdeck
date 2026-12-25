"""Customer-visible fields shared by the workbook and print view."""

import base64
import io
import re

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.drawing.image import Image
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .compare import Plan

NOTICE = "Eine fehlende MAC-Adresse belegt keinen Ausfall. Ohne VLAN ist nur die Präsenz prüfbar."
ILLEGAL = re.compile(r"[\x00-\x08\x0b-\x0c\x0e-\x1f\ufffe\uffff]")
CELL_ALIGN = Alignment(wrap_text=True, vertical="top")
HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", fgColor="243958")


def sections(plan: Plan, report: dict, appendix: bool) -> dict:
    brand = plan.brand
    rows = report["rows"]
    summary = [
        ["Projekt", plan.name],
        ["Kunde", plan.customer],
        ["Datum", plan.day.strftime("%d.%m.%Y")],
        ["Firma", brand.company],
        ["Techniker", brand.technician],
        ["MAC-Adressen", str(len({r["mac"] for r in rows}))],
        ["Einträge", str(len(rows))],
        ["Ungeklärt", str(report["unresolved"])],
        *[[f"Aktuell · {k}", str(v)] for k, v in report["counts"].items()],
        ["Seit Umbau wie erwartet gesehen", str(sum(r["cumulative"] == "Ja" for r in rows))],
        *[["Hinweis", w] for w in report["warnings"]],
        ["Hinweis", NOTICE],
        ["Fusszeile", brand.footer],
    ]
    tables = {
        "Übersicht": [["MAC-Abgleich", "Angaben"], *[r for r in summary if r[1]]],
        "Switches": [
            ["Etappe", "Auswertung", "Seite", "Switch", "Zuordnung"],
            *[
                [
                    s.stage,
                    "Aktiv" if s.stage in plan.active else "Ausstehend",
                    "Nachher" if s.after else "Vorher",
                    s.name,
                    s.peer,
                ]
                for s in plan.switches
            ],
        ],
        "Zuordnungen": [
            ["Typ", "Vorher", "Erwartet"],
            *[["VLAN", a, b] for a, b in plan.vlans.items()],
            *[["Port", a, b] for a, b in plan.ports.items()],
        ],
        "Erfassungen": [
            [
                "Switch",
                "Seite",
                "Erfassungszeitpunkt (lokal)",
                "Stand",
                "Format",
                "Einträge",
                "Import",
                "Ausgelassen",
                "Ausgeschlossene Ports",
            ],
            *[
                [
                    c["name"],
                    "Nachher" if c["after"] else "Vorher",
                    c["time"],
                    "Verworfen" if c.get("discarded") else "Aktuell" if c["current"] else "Früher",
                    c["format"],
                    str(c["count"]),
                    "Teilweise" if c["status"] == "partial" else "Vollständig",
                    str(c["skipped"]),
                    c["excluded"],
                ]
                for c in report["history"]
            ],
        ],
        "Abweichungen": [
            [
                "MAC",
                "Vorher",
                "Soll (VLAN / Port)",
                "Aktuell",
                "Befund",
                "Bearbeitung",
                "Kommentar",
            ],
            *[
                [
                    r["mac"],
                    r["old"],
                    " ".join([r["expected"], r["port"]]),
                    r["now"],
                    r["status"],
                    r["state"],
                    r["comment"],
                ]
                for r in rows
                if r["state"] or r["comment"]
            ],
        ],
    }
    if appendix:
        tables["Vergleichsergebnisse"] = [
            [
                "MAC",
                "Hersteller",
                "IP-Adressen",
                "Vorher",
                "Soll-VLAN",
                "Soll-Port",
                "Nachher (aktuell)",
                "Befund",
                "Wie erwartet gesehen",
            ],
            *[
                [
                    r["mac"],
                    r["vendor"],
                    ", ".join(r["ips"]),
                    r["old"],
                    r["expected"],
                    r["port"],
                    r["now"],
                    r["status"],
                    r["cumulative"],
                ]
                for r in rows
            ],
        ]
        tables["Verlauf"] = [
            [
                "MAC",
                "Vorher",
                "Zuletzt vorher",
                "Erstmals wieder gesehen",
                "Zuletzt gesehen",
                "Alle Orte seit Umbau",
            ],
            *[
                [r["mac"], r["old"], r["lastBefore"], r["first"], r["last"], r["history"]]
                for r in rows
            ],
        ]
    return tables


def workbook(plan: Plan, report: dict) -> bytes:
    wb = Workbook(write_only=True)
    for title, table in sections(plan, report, True).items():
        ws = wb.create_sheet(title)
        ws.freeze_panes = "A2"
        if title == "Übersicht" and plan.brand.logo:
            logo = Image(io.BytesIO(base64.b64decode(plan.brand.logo.split(",")[1])))
            scale = min(180 / logo.width, 70 / logo.height)
            logo.width *= scale
            logo.height *= scale
            ws.add_image(logo, "D2")
        for i, label in enumerate(table[0], 1):
            ws.column_dimensions[get_column_letter(i)].width = (
                75 if title == "Übersicht" and i == 2 else max(24, len(label) + 5)
            )
        ws.auto_filter.ref = f"A1:{get_column_letter(len(table[0]))}{len(table)}"
        for n, row in enumerate(table):
            cells = []
            for value in row:
                text = ILLEGAL.sub("", value)
                cell = WriteOnlyCell(ws, value=text)
                cell.data_type = "s"
                cell.alignment = CELL_ALIGN
                if not n:
                    cell.font = HEADER_FONT
                    cell.fill = HEADER_FILL
                cells.append(cell)
            ws.append(cells)
    data = io.BytesIO()
    wb.save(data)
    return data.getvalue()
