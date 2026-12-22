"""Completion review and explicit, shared customer columns for every report format."""

from collections import defaultdict
from copy import copy
from io import BytesIO

from . import sizing

KINDS = dict(
    building="Gebäude",
    floor="Stockwerk",
    room="Raum",
    rack="Rack",
    switch="Switch",
    access_point="Access Point",
    device="Gerät",
    interface="Schnittstelle",
    link="Verbindung",
)
PRIORITY = {"must": "Muss", "should": "Soll", "optional": "Optional", "": ""}
CATEGORIES = dict(current_state="IST", target_state="SOLL", constraint="Vorgabe")
ACTIONS = dict(
    open="Unentschieden",
    reuse="Weiterverwenden",
    replace="Ersetzen",
    expand="Erweitern",
    remove="Entfernen",
)
SUPPLY = dict(reuse="Weiterverwenden", customer="Kunde", new="Neu", open="Offen")
OWNERS = dict(customer="Kunde", vendor="Hersteller", internal="Intern", third_party="Drittpartei")
STATES = dict(
    open="Offen",
    investigating="In Abklärung",
    resolved="Erledigt",
    accepted="Akzeptiert",
    na="Nicht zutreffend",
)
LEVELS = ["Nicht beurteilt", "Ausreichend", "Eingeschränkt", "Unzureichend"]


def label(data, key):
    names = []
    while key in data["objects"]:
        obj = data["objects"][key]
        names.append(obj["name"])
        key = obj["rack"] or obj["parent"] or obj["site"]
    return " · ".join([data["sites"].get(key, "Projekt"), *reversed(names)])


def effective(data, row):
    return data["answers"].get(row["source"] + ":" + row["id"], {}) if not row["pending"] else {}


def request_approved(task):
    return (
        task["owner"] == "customer"
        and task.get("approved")
        and task["status"] in ("open", "investigating")
    )


def review(lib, data, ev, withheld, allowed):
    groups = defaultdict(list)
    levels = defaultdict(int)
    causes = defaultdict(list)
    risks = []
    approvals = []

    def add(group, text, context, question="", domain="", rank=2):
        item = dict(
            text=text, where=label(data, context), context=context, question=question, domain=domain
        )
        groups[group].append(item)
        if domain:
            causes[domain].append(item)
            levels[domain] = max(levels[domain], rank)

    for row in ev["rows"]:
        ctx, qid = row["context"], row["id"]
        q = lib.questions[qid]
        a = effective(data, row)
        domain = q["domain"]
        state = a.get("state", "unanswered")
        if row["done"]:
            levels[domain] = max(levels[domain], 1)
        if state != "unanswered" and (a.get("visibility") or q["visibility"]) == "review":
            approvals.append(
                dict(context=ctx, question=qid, where=label(data, ctx), text=q["title"])
            )
        if not row["done"]:
            if (ctx, qid) in withheld:
                group = "Nicht in Kundenanfragen"
            elif row["pending"]:
                group = "Bestätigung ausstehend"
            elif q["answer"]["type"] == "document_request":
                group = "Fehlende Dokumente"
            elif state in ("unknown", "clarify"):
                group = "Abklärungen"
            elif row["required"]:
                group = "Fehlende Pflichtantworten"
            elif q["planning_critical"]:
                group = "Fehlende Planungsgrundlagen"
            elif a.get("later"):
                group = "Zurückgestellt"
            else:
                continue
            text = q["title"]
            if reason := withheld.get((ctx, qid)):
                text += " · " + reason
            add(group, text, ctx, qid, domain, 3 if q["planning_critical"] else 2)
        elif a.get("later"):
            add("Zurückgestellt", q["title"], ctx, qid, domain)
    for e in ev["entries"]:
        if e["type"] != "raise_finding":
            continue
        decision = data["reviews"].get(e["id"], {})
        status = decision.get("status", "open")
        if status == "accepted":
            risks.append(
                dict(where=label(data, e["context"]), text=e["message"], reason=decision["reason"])
            )
        if status not in ("open", "investigating"):
            continue
        conflict = e["severity"] == "conflict"
        affected = {
            lib.questions[k.split(":")[1]]["domain"] for r in e["reasons"] for k in r["inputs"]
        }
        if not affected:
            affected = {e["domain"]}
        group = "Offene Konflikte" if conflict else "Warnungen"
        add(group, e["message"], e["context"])
        for domain in affected:
            causes[domain].append(groups[group][-1])
            levels[domain] = max(levels[domain], 3 if conflict else 2)
    for t in data["tasks"].values():
        if t["status"] in ("open", "investigating"):
            q = lib.questions.get(t["question"], {})
            customer = t["owner"] == "customer"
            group = "Kundenrückmeldungen" if customer else "Weitere Pendenzen"
            text = t["description"]
            key = (t["context"], t["question"])
            if customer and (not request_approved(t) or (t["question"] and key not in allowed)):
                if key in withheld:
                    continue
                group = "Nicht in Kundenanfragen"
                text += (
                    " · Freigabe der Kundenpendenz fehlt."
                    if not t.get("approved")
                    else " · Verknüpfte Frage ist inaktiv oder nicht für Kunden freigegeben."
                )
            add(
                group,
                text,
                t["context"],
                t["question"],
                q.get("domain", ""),
            )
    quantities = ev["sizing"]
    for ctx, rack in quantities["racks"].items():
        for m in rack["metrics"]:
            domain = sizing.DOMAINS[m["key"]]
            if m["needed"] is None or m["available"] is None:
                add(
                    "Unvollständige Berechnungen",
                    m["title"] + " · Bedarf oder Bestand offen",
                    ctx,
                    domain=domain,
                )
            else:
                levels[domain] = max(levels[domain], 1)
        for warning in rack["warnings"]:
            add(
                "Warnungen",
                warning,
                ctx,
                domain="power" if warning.startswith("Netzteilausfall") else "lan",
            )
    for gap in quantities["gaps"]:
        add(
            "Unvollständige Berechnungen",
            "Anschluss oder Optik · Seite " + gap["side"].upper(),
            gap["context"],
            domain="passive",
        )
    if data["fields"]["plan"]["license_model"] != "unknown" and quantities["licenses"] is None:
        add("Unvollständige Berechnungen", "Lizenzbasis fehlt", "project", domain="management")
    return dict(
        total=ev["total"],
        done=ev["done"],
        required=ev["required"],
        groups=groups,
        risks=risks,
        answered=sum(effective(data, r).get("state") == "answered" for r in ev["rows"]),
        approvals=approvals,
        domains=[
            dict(title=d["title"], level=LEVELS[levels[d["id"]]], causes=causes[d["id"]])
            for d in lib.data["domains"]
        ],
    )


def value_text(data, q, a):
    state = a.get("state", "unanswered")
    if state != "answered":
        return dict(
            unknown="Unbekannt", clarify="Abklären", na="Nicht zutreffend", unanswered="Offen"
        )[state]
    spec = q["answer"]
    value = a["value"]

    def display(fmt, v):
        if isinstance(v, bool):
            return "Ja" if v else "Nein"
        return next((c["label"] for c in fmt.get("choices", []) if c["id"] == v), str(v))

    if spec["type"] == "table":
        return "\n".join(
            " · ".join(
                c["label"] + " – " + display(c, line[c["id"]])
                for c in spec["columns"]
                if c["id"] in line
            )
            for line in value
        )
    if spec["type"] == "object_reference":
        return label(data, value)
    if spec["type"] == "document_request":
        return "Vorhanden" if value == "available" else "Ausstehend"
    if isinstance(value, list):
        separator = " – " if spec["type"] == "range" else ", "
        return separator.join(display(spec, v) for v in value) + (
            " " + spec["unit"] if spec.get("unit") else ""
        )
    return display(spec, value) + (" " + spec["unit"] if spec.get("unit") else "")


def inventory(data):
    sites = [["Standort", "Typ", "Bezeichnung", "Übergeordnet", "Höhe (HE)", "Ports"]]
    devices = [
        [
            "Standort / Rack",
            "Typ",
            "Bezeichnung",
            "Anzahl",
            "Hersteller",
            "Modell",
            "Software",
            "Ports",
            "PoE (W)",
            "Massnahme",
        ]
    ]
    links = [
        ["Verbindung", "Anzahl", "Ende A", "Ende B", "Medium", "Länge (m)", "Bezug", "Massnahme"]
    ]
    for site in data["sites"].values():
        sites.append([site, "Standort", "", "", "", ""])
    for obj in data["objects"].values():
        d = obj["details"]
        kind = obj["kind"]
        parent = obj["rack"] or obj["parent"]
        where = label(data, parent or obj["site"])
        if kind == "link":
            ends = [
                " · ".join(
                    filter(
                        None,
                        [
                            label(data, d[side]) if d.get(side) else "Offen",
                            d.get("port_" + side),
                            d.get("connector_" + side),
                            d.get("optic_" + side),
                        ],
                    )
                )
                for side in ("a", "b")
            ]
            links.append(
                [
                    obj["name"],
                    obj["quantity"],
                    *ends,
                    d.get("media", ""),
                    d.get("length", ""),
                    SUPPLY[d.get("supply", "open")],
                    ACTIONS[d.get("action", "open")],
                ]
            )
        elif kind in sizing.EQUIPMENT or kind == "interface":
            devices.append(
                [
                    where,
                    KINDS[kind],
                    obj["name"],
                    obj["quantity"],
                    d.get("manufacturer", ""),
                    d.get("model", ""),
                    d.get("software", ""),
                    d.get("ports", ""),
                    d.get("budget", d.get("poe", "")),
                    ACTIONS[d.get("action", "open")],
                ]
            )
        else:
            sites.append(
                [
                    data["sites"][obj["site"]],
                    KINDS[kind],
                    obj["name"],
                    where if parent else "",
                    d.get("units", ""),
                    d.get("capacity", ""),
                ]
            )
    return {"Standorte und Racks": sites, "Geräte": devices, "Verkabelung": links}


def quantities(data, size):
    rows = [
        ["Bereich", "Grösse", "Basis", "Wachstum %", "Reserve %", "Bedarf", "Bestand", "Einheit"]
    ]
    for ctx, rack in size["racks"].items():
        for m in rack["metrics"]:
            rows.append(
                [
                    label(data, ctx),
                    m["title"],
                    m["base"],
                    m["growth"],
                    m["margin"],
                    m["needed"],
                    m["available"],
                    m["unit"],
                ]
            )
    for key, title in (
        ("equipment", "Geräte"),
        ("links", "Verbindungen"),
        ("managed", "Verwaltete Geräte"),
        ("nac", "NAC-Endgeräte"),
        ("licenses", "Lizenzen"),
    ):
        if size[key] is not None and (size[key] or key not in ("equipment", "links")):
            rows.append(["Projekt", title, "", "", "", size[key], "", "Stück"])
    for optic in size["optics"]:
        rows.append(
            [SUPPLY[optic["supply"]], optic["type"], "", "", "", optic["count"], "", "Stück"]
        )
    return [["Offen" if v is None else v for v in row] for row in rows]


def public_quantities(engine, data, size, allowed):
    # A hidden answer must not reappear as a quantity. Omit affected rows
    # rather than publishing alternative results from a different input set.
    restricted = copy(engine)
    restricted.blocked = engine.blocked | {
        key for key in engine.active if tuple(key.split(":")) not in allowed
    }
    visible = sizing.calculate(restricted)
    rows = quantities(data, size)
    safe = {tuple(row) for row in quantities(data, visible)}
    return [row for row in rows if tuple(row) in safe]


def build(engine, data, ev, brand, stamp):
    """Only tables and approved captions in public are reachable by print and copy."""
    lib = engine.lib
    f = data["fields"]
    intro = [
        ["Projektangaben", "Inhalt"],
        ["Kunde", f["customer"]],
        ["Projekt", f["name"]],
        ["Stand", stamp],
    ]
    for k, n in (
        ("appointment", "Termin"),
        ("summary", "Kurzfassung"),
        ("goals", "Ziele"),
        ("constraints", "Rahmenbedingungen"),
    ):
        if f[k]:
            intro.append([n, f[k]])
    answers = [["Thema", "Bereich", "Art", "Frage", "Antwort"]]
    requirements = [["Thema", "Bereich", "Art", "Priorität", "Anforderung", "Angabe"]]
    requests = [["Bereich", "Offene Frage oder Unterlage", "Termin"]]
    private = [["Bereich", "Frage", "Antwort", "Kommentar", "Herkunft"]]
    allowed = set()
    assigned = defaultdict(list)
    withheld = {}
    for task in data["tasks"].values():
        assigned[task["context"], task["question"]].append(task)
    for row in ev["rows"]:
        if row["pending"]:
            continue
        ctx, qid = row["context"], row["id"]
        q = lib.questions[qid]
        a = effective(data, row)
        where = label(data, ctx)
        topic = lib.topics[q["topic"]]["title"]
        text = value_text(data, q, a)
        if a:
            private.append(
                [
                    where,
                    q["title"],
                    text,
                    a["comment"],
                    lib.data["metadata"]["origins"].get(a.get("origin"), ""),
                ]
            )
        if (a.get("visibility") or q["visibility"]) != "customer":
            continue
        allowed.update([(ctx, qid), (row["source"], qid)])
        if a.get("state") == "answered" and row["done"]:
            answers.append([topic, where, CATEGORIES[q["category"]], q["title"], text])
            if q["category"] != "current_state":
                requirements.append(
                    [
                        topic,
                        where,
                        CATEGORIES[q["category"]],
                        PRIORITY[a["priority"]],
                        q["title"],
                        text,
                    ]
                )
        elif not row["done"] and (
            a.get("state") in ("clarify", "unknown")
            or q["answer"]["type"] == "document_request"
            and (row["required"] or a.get("value") == "outstanding")
        ):
            linked = assigned[ctx, qid]
            if ctx != row["source"]:
                linked = linked + assigned[row["source"], qid]
            if not linked:
                requests.append([where, q["title"], ""])
            elif not any(request_approved(t) for t in linked):
                active = [t for t in linked if t["status"] in ("open", "investigating")]
                if not active:
                    reason = "Pendenz abgeschlossen. Antwort klären oder Pendenz wieder öffnen."
                elif any(t["owner"] == "customer" for t in active):
                    reason = "Freigabe der Kundenpendenz fehlt."
                else:
                    reason = "Abklärung ist nicht dem Kunden zugewiesen."
                withheld[ctx, qid] = reason
    requirements[1:] = sorted(
        requirements[1:], key=lambda r: (r[0], ["Muss", "Soll", "Optional", ""].index(r[3]))
    )
    tasks = [["Bereich", "Pendenz", "Zuständig", "Stand", "Termin", "Kontakt", "Ergebnis"]]
    for t in data["tasks"].values():
        where = label(data, t["context"])
        tasks.append(
            [
                where,
                t["description"],
                OWNERS[t["owner"]],
                STATES[t["status"]],
                t["due"] or "",
                t["contact"],
                t["outcome"],
            ]
        )
        if request_approved(t) and (not t["question"] or (t["context"], t["question"]) in allowed):
            requests.append([where, t["description"], t["due"] or ""])
    photos = []
    for key, p in sorted(data["photos"].items(), key=lambda item: item[1]["position"]):
        if not p["approved"]:
            continue
        kind, _, target = p["target"].partition(":")
        if kind == "question" and tuple(target.split(":")) not in allowed:
            continue
        if kind == "topic" and not any(lib.questions[qid]["topic"] == target for _, qid in allowed):
            continue
        photos.append(dict(id=key, caption=p["caption"], rotation=p["rotation"]))
    notes = [
        ["Bereich", "Interne Angabe", "Inhalt"],
        ["Projekt", "Notizen", f["notes"]],
        ["Projekt", "Kontakte", f["contacts"]],
    ]
    for ctx, obj in data["objects"].items():
        for k, n in (("notes", "Notizen"), ("serial", "Seriennummer"), ("path", "Trasse")):
            if obj["details"].get(k):
                notes.append([label(data, ctx), n, obj["details"][k]])
    for ctx, rack in ev["sizing"]["racks"].items():
        for m in rack["metrics"]:
            if m["reason"]:
                notes.append([label(data, ctx), m["title"], m["reason"]])
    for e in ev["entries"]:
        if e["type"] == "raise_finding":
            r = data["reviews"].get(e["id"], {})
            notes.append(
                [
                    label(data, e["context"]),
                    e["message"],
                    STATES[r.get("status", "open")] + " " + r.get("reason", ""),
                ]
            )
    public = {
        "Übersicht": intro,
        "Anforderungen": requirements,
        "Fragen und Antworten": answers,
        **inventory(data),
        "Berechnungen": public_quantities(engine, data, ev["sizing"], allowed),
        "Pendenzen": requests,
    }
    return dict(
        public=public,
        photos=photos,
        brand=brand,
        internal={
            "Berechnungen": quantities(data, ev["sizing"]),
            "Alle Antworten": private,
            "Alle Pendenzen": tasks,
            "Intern": notes,
        },
        review=review(lib, data, ev, withheld, allowed),
    )


def workbook(report, variant):
    tables = report["public"]
    if variant == "requests":
        tables = {"Übersicht": tables["Übersicht"][:4], "Kundenanfragen": tables["Pendenzen"]}
    if variant == "internal":
        tables = {**tables, **report["internal"]}
    from openpyxl import Workbook
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    book = Workbook()
    book.remove(book.active)
    for name, rows in tables.items():
        sheet = book.create_sheet(name)
        sheet.freeze_panes = "A2"
        for i, row in enumerate(rows, 1):
            for j, value in enumerate(row, 1):
                cell = sheet.cell(i, j)
                if isinstance(value, str):
                    cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)
                    cell.data_type = "s"
                else:
                    cell.value = value
                cell.alignment = Alignment(wrap_text=True, vertical="top")
                if i == 1:
                    cell.fill = PatternFill("solid", fgColor="203854")
                    cell.font = Font(bold=True, color="FFFFFF")
                    sheet.column_dimensions[get_column_letter(j)].width = (
                        46
                        if value
                        in (
                            "Frage",
                            "Anforderung",
                            "Angabe",
                            "Antwort",
                            "Offene Frage oder Unterlage",
                            "Inhalt",
                            "Pendenz",
                            "Kommentar",
                        )
                        else 24
                    )
                elif i % 2 == 0:
                    cell.fill = PatternFill("solid", fgColor="EFF4F8")
        sheet.auto_filter.ref = sheet.dimensions
    output = BytesIO()
    book.save(output)
    return output.getvalue()
