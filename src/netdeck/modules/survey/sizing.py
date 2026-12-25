"""Vendor-neutral quantities from a single source per resource. Round once at the end."""

from collections import defaultdict
from decimal import Decimal
from math import ceil

from .inventory import EQUIPMENT

UNITS = {"ports": "Ports", "poe": "W", "space": "HE", "power": "W", "uplinks": "Verbindungen"}
DOMAINS = dict(ports="lan", poe="power", space="passive", power="power", uplinks="core")
NAMES = {
    "ports": "Access-Ports",
    "poe": "PoE",
    "space": "Rackplatz",
    "power": "Strombedarf",
    "uplinks": "Uplinks",
}
STRATEGIES = {
    "used": "Gemessene Nutzung",
    "like": "Wie bisher",
    "patched": "Gepatchte Dosen",
    "outlets": "Alle Dosen",
    "manual": "Manuelle Angabe",
    "inventory": "Gerätebestand",
    "profile": "Endgeräteprofile",
    "answers": "Gespräch",
}
SOURCE_QUESTIONS = {
    "like": "lan.ports.installed",
    "manual": "lan.ports.manual",
    "used": "lan.ports.used",
    "patched": "passive.copper.patch",
    "outlets": "passive.copper.sockets",
}


def total(values):
    values = list(values)
    if not values or None in values:
        return None
    return round(sum(values), 6)


def first(*values):
    return next((v for v in values if v is not None), None)


def metric(key, base, capacity, source, growth, margin, override):
    grown = required = None
    if base is not None:
        raw = Decimal(str(base)) * (100 + Decimal(str(growth))) / 100
        grown = float(raw)
        required = ceil(raw * (100 + Decimal(str(margin))) / 100)
    final = override["value"] if override else required
    delta = capacity - final if capacity is not None and final is not None else None
    return dict(
        key=key,
        title=NAMES[key],
        unit=UNITS[key],
        base=base,
        source=source,
        growth=growth,
        grown=grown,
        margin=margin,
        calculated=required,
        needed=final,
        available=capacity,
        delta=delta,
        reason=override["reason"] if override else "",
    )


def ports_and_poe(lines):
    """Shared groups repeat the same physical ports. Sum watts per device group."""
    groups = {}
    power = []
    # Reassemble a split device group before comparing shared connections.
    members = defaultdict(list)
    for i, (name, count, watts, member) in enumerate(lines):
        members[name.strip().casefold(), member or i].append(count)
        power.append(watts)
    for (name, member), counts in members.items():
        key = name or member
        count = total(counts)
        if count is None or key in groups and groups[key] is None:
            groups[key] = None
        else:
            groups[key] = max(groups.get(key, 0), count)
    return total(groups.values()), total(power)


def endpoint_values(device):
    d = device["details"]
    qty = device["quantity"]
    count = d.get("connections")
    if count is None and device["kind"] == "access_point":
        count = 1
    return (
        d.get("shared", ""),
        count * qty if count is not None else None,
        round(d["poe"] * qty, 6) if "poe" in d else None,
        d.get("split_group"),
    )


def profile_values(row):
    ports = row.get("field_3")
    watts = row.get("field_6")
    return (
        row.get("field_7", ""),
        ports,
        ports * watts if watts is not None and ports is not None else None,
        None,
    )


def rack_capacity(engine, key, rack, links):
    plan = engine.fields.plan
    d = rack["details"]

    def answer(q, ctx=key):
        a = engine.read(ctx + ":" + q)
        return a["value"] if a and a.get("state") == "answered" else None

    devices = {
        k: o for k, o in engine.objects.items() if o.get("rack") == key and o["kind"] in EQUIPMENT
    }
    switches = {k: o for k, o in devices.items() if o["kind"] == "switch"}
    wanted = {k: o for k, o in devices.items() if o["details"].get("action") != "remove"}
    current = {k: o for k, o in switches.items() if o["details"].get("action") != "expand"}

    def summed(items, attr, question=None):
        values = []
        for oid, obj in items.items():
            v = obj["details"].get(attr)
            if v is None and question:
                v = answer(question, oid)
            values.append(None if v is None else v * obj["quantity"])
        return total(values)

    inventory = ports_and_poe(endpoint_values(o) for o in wanted.values() if o["kind"] != "switch")
    profiles = ports_and_poe(profile_values(r) for r in answer("lan.ports.bundle") or [])
    computed = {"inventory": inventory, "profile": profiles}
    strategy = first(d.get("strategy"), answer("lan.ports.strategy"), "manual")
    source = STRATEGIES[strategy]
    installed = first(d.get("capacity"), summed(current, "ports"), answer("lan.ports.installed"))
    used = first(answer("lan.ports.used"), summed(current, "used"))
    if strategy in computed:
        base = computed[strategy][0]
    else:
        base = first(
            d.get("demand"),
            answer(SOURCE_QUESTIONS[strategy]),
            # Assessments pinned before 3.0.0-draft.3 counted outlets.
            answer("passive.copper.all") if strategy == "outlets" else None,
            installed if strategy == "like" else used if strategy == "used" else None,
        )
    extra = first(d.get("additional"), answer("lan.ports.additional"), 0)
    if strategy == "used" and "demand" not in d:
        extra += answer("lan.ports.idle") or 0
    if base is not None:
        base += extra
    evidence = first(d.get("evidence"), answer("lan.ports.evidence"))
    warnings = []
    if isinstance(evidence, str):
        evidence = [evidence]
    if {"estimate", "snapshot"}.intersection(evidence or []):
        warnings.append(
            "Schätzung oder Momentaufnahme mit längerem Beobachtungszeitraum abgleichen."
        )
    if inventory[0] is not None and profiles[0] is not None and inventory[0] != profiles[0]:
        warnings.append(f"Abweichung Bestand ({inventory[0]}) und Profilen ({profiles[0]} Ports).")
    if inventory[1] is not None and profiles[1] is not None and inventory[1] != profiles[1]:
        warnings.append(
            f"PoE weicht ab · Gerätebestand {inventory[1]:g} W, Profile {profiles[1]:g} W."
        )
    poe_source = d.get("poe_source", "inventory")
    poe = computed[poe_source][1] if poe_source in computed else d.get("poe_demand")
    budget = first(d.get("budget"), summed(current, "budget", "power.poe.budget"))
    height = first(d.get("space"), summed(wanted, "height"))
    units = first(d.get("units"), answer("passive.rack.units"))
    power = first(d.get("power_demand"), summed(wanted, "watts"))
    uplink_links = [o for o in links if o["details"].get("uplink", True)]
    # Explicit removals count as a documented zero, not a missing link list.
    uplinks = (
        sum(o["quantity"] for o in uplink_links if o["details"].get("action") != "remove")
        if uplink_links
        else summed(current, "uplinks")
    )
    growth = first(d.get("growth"), plan.growth)
    margins = plan.margins
    overrides = d.get("corrections", {})

    def row(kind, value, capacity, label, reserve=0):
        return metric(
            kind,
            value,
            capacity,
            label,
            growth if kind in ("ports", "poe", "space") else 0,
            reserve,
            overrides.get(kind),
        )

    rows = [
        row(
            "ports",
            base,
            installed,
            source,
            first(d.get("port_margin"), answer("lan.ports.margin"), margins.ports),
        ),
        row(
            "poe",
            poe,
            budget,
            STRATEGIES[poe_source],
            first(d.get("poe_margin"), answer("power.poe.margin"), margins.poe),
        ),
        row(
            "space",
            height,
            units,
            "Manuelle Angabe" if "space" in d else "Gerätebestand",
            first(d.get("space_margin"), answer("passive.rack.reserve"), margins.space),
        ),
        row(
            "power",
            power,
            d.get("power"),
            "Manuelle Angabe" if "power_demand" in d else "Gerätebestand",
        ),
        row(
            "uplinks",
            d.get("required_uplinks"),
            uplinks,
            "Verbindungen" if uplink_links else "Switches",
        ),
    ]
    return dict(
        failure=power_failure(engine, current, rows[1], answer, warnings),
        metrics=rows,
        warnings=warnings,
        additional=extra,
        endpoints=[
            dict(id=k, name=o["name"], quantity=o["quantity"], watts=endpoint_values(o)[2])
            for k, o in wanted.items()
            if o["kind"] != "switch"
        ],
    )


def power_failure(engine, switches, poe, answer, warnings):
    """Bound the remaining rack capacity for one PSU loss, not simultaneous losses."""
    affected = [k for k in switches if k + ":power.poe.shed" in engine.active]
    if not affected:
        return None
    if any(answer("power.poe.shed", k) is False for k in affected):
        warnings.append(
            "Netzteilausfall · Bedarf der priorisierten Geräte mit der Restleistung prüfen."
        )
        return None
    single_switch = sum(o["quantity"] for o in switches.values()) == 1
    losses = []
    for key in affected:
        remaining = answer("power.poe.survive", key)
        normal = first(switches[key]["details"].get("budget"), answer("power.poe.budget", key))
        if single_switch:
            normal = poe["available"]
        if (
            answer("power.poe.shed", key) is not True
            or remaining is None
            or normal is None
            or remaining > normal
        ):
            break
        losses.append(normal - remaining)
    if (
        len(losses) != len(affected)
        or poe["needed"] is None
        or poe["available"] is None
        or len(affected) != len(switches)
        or max(losses) > poe["available"]
    ):
        warnings.append(
            "Netzteilausfall · Weiterbetrieb, Bedarf und Restleistung pro Switch klären."
        )
        return None
    return dict(needed=poe["needed"], available=round(poe["available"] - max(losses), 6))


def physical_rack(objects, key):
    while key:
        obj = objects[key]
        if obj["kind"] == "rack":
            return key
        key = obj.get("rack") or obj.get("parent")
    return None


def population(engine, devices, source, kind):
    if source == "manual":
        return getattr(engine.fields.plan, kind + "_count")
    if source == "inventory":
        values = []
        for item in devices:
            d = item["details"]
            default = (
                True if kind == "managed" and item["kind"] in ("access_point", "switch") else None
            )
            flag = d.get(kind, default)
            values.append(None if flag is None else item["quantity"] if flag else 0)
        return total(values)
    question = "nac.strategy.population" if kind == "nac" else "management.platform.inventory"
    # A shared site table is a single population, not one copy for each site.
    inputs = {}
    for ctx in engine.sites:
        key = ctx + ":" + question
        a = engine.read(key)
        if not a or a.get("state") != "answered":
            return None
        inputs[engine.source(key)] = a["value"]
    numbers = []
    for group in inputs.values():
        for line in group:
            amount = str(line.get("field_2", "")).strip()
            if not amount.isdecimal() or len(amount) > 10:
                return None
            numbers.append(int(amount))
    return total(numbers)


def calculate(engine):
    objects = engine.objects
    plan = engine.fields.plan
    devices = []
    routes = defaultdict(list)
    attached = defaultdict(list)
    optics = defaultdict(int)
    gaps = []
    link_count = 0
    for key, obj in objects.items():
        if obj["kind"] in EQUIPMENT and obj["details"].get("action") != "remove":
            devices.append(obj)
        if obj["kind"] != "link":
            continue
        d = obj["details"]
        racks = {physical_rack(objects, k) for k in (key, d.get("a"), d.get("b"))}
        racks.update(o.get("rack") for o in objects.values() if key in o["fibers"])
        for rack in racks - {None}:
            attached[rack].append(obj)
        if d.get("action") == "remove":
            continue
        link_count += obj["quantity"]
        for side in ("a", "b"):
            optic = d.get("optic_" + side)
            if optic and optic != "-":
                optics[optic, d.get("supply", "open")] += obj["quantity"]
            if not optic or not d.get(side):
                gaps.append(dict(context=key, side=side))
        if d.get("redundant") and d.get("path"):
            routes[
                obj["site"], d["redundant"].strip().casefold(), d["path"].strip().casefold()
            ].append(key)
    racks = {
        k: rack_capacity(engine, k, o, attached[k])
        for k, o in objects.items()
        if o["kind"] == "rack"
    }
    nac = population(engine, devices, plan.population, "nac")
    managed = population(engine, devices, plan.managed, "managed")
    basis = {"endpoint": nac, "managed": managed, "unknown": None}[plan.license_model]
    return dict(
        racks=racks,
        nac=nac,
        managed=managed,
        licenses=None if basis is None else ceil(basis / plan.per_license),
        equipment=sum(o["quantity"] for o in devices),
        links=link_count,
        optics=[dict(type=k[0], supply=k[1], count=n) for k, n in optics.items()],
        gaps=gaps,
        common_paths=[
            ids for ids in routes.values() if sum(objects[i]["quantity"] for i in ids) > 1
        ],
    )


def findings(sizing, objects, identity):
    for ctx, rack in sizing["racks"].items():
        failure = rack["failure"]
        if failure and failure["needed"] > failure["available"]:
            yield dict(
                id=identity("poe_failure", ctx, failure),
                domain="power",
                context=ctx,
                type="raise_finding",
                severity="conflict",
                message=f"PoE bei Netzteilausfall · {failure['needed']:g} W benötigt, "
                f"{failure['available']:g} W verbleiben.",
                next="Restleistung und Verteilung der angeschlossenen Geräte prüfen.",
                reasons=[],
            )
        for row in rack["metrics"]:
            if row["delta"] is None or row["delta"] >= 0:
                continue
            title = row["title"]
            unit = row["unit"]
            yield dict(
                id=identity("capacity", ctx, row),
                domain=DOMAINS[row["key"]],
                context=ctx,
                type="raise_finding",
                severity="conflict",
                message=(
                    f"{title} · {row['needed']} {unit} benötigt, "
                    f"{row['available']:g} {unit} vorhanden."
                ),
                next="Berechnungsbasis und Reserve prüfen oder zusätzliche Kapazität vorsehen.",
                reasons=[],
            )
    for ids in sizing["common_paths"]:
        first_link = objects[ids[0]]
        path = first_link["details"]["path"]
        names = ", ".join(objects[k]["name"] for k in ids)
        yield dict(
            id=identity("path", [(k, objects[k]) for k in ids]),
            context=ids[0],
            domain="passive",
            type="raise_finding",
            severity="conflict",
            message=f"Redundante Verbindungen auf gemeinsamer Trasse «{path}» · {names}.",
            next="Getrennte Leitungswege mit dem Betreiber prüfen.",
            reasons=[],
        )
