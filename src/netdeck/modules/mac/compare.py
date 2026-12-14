"""Evaluate observations across the active stages of one migration."""

import base64
import io
from collections import Counter, defaultdict
from datetime import date, datetime
from functools import lru_cache
from typing import Annotated, Literal, NamedTuple

from netaddr import OUI, NotRegisteredError
from PIL import Image
from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, field_validator

from .parse import VERSION, Source, parse

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Text = Annotated[str, StringConstraints(max_length=500)]
Vlan = Annotated[str, StringConstraints(pattern=r"^[1-9][0-9]{0,3}$")]


class Brand(BaseModel):
    company: Text = ""
    technician: Text = ""
    footer: Text = ""
    logo: str = Field(default="", max_length=1_500_000)

    @field_validator("logo")
    @classmethod
    def validate_logo(cls, value: str) -> str:
        if not value:
            return ""
        try:
            prefix, encoded = value.split(",", 1)
            if prefix not in {"data:image/png;base64", "data:image/jpeg;base64"}:
                raise ValueError
            with Image.open(
                io.BytesIO(base64.b64decode(encoded, validate=True)), formats=["PNG", "JPEG"]
            ) as image:
                if image.width > 2400 or image.height > 2400:
                    raise ValueError
                image.load()
        except (ValueError, OSError, Image.DecompressionBombError) as exc:
            raise ValueError("Invalid logo") from exc
        return value


class Capture(Source):
    time: AwareDatetime
    version: int = VERSION
    status: str = ""


class Switch(BaseModel):
    name: Name
    after: bool
    stage: Name = "1"
    peer: Text = ""
    captures: list[Capture] = []


class Review(BaseModel):
    evidence: str = ""
    state: Literal["Offen", "In Abklärung", "Geklärt"] = "Offen"
    note: Text = ""
    comment: Text = ""


class Plan(BaseModel):
    name: Name = "Schnellvergleich"
    customer: Text = ""
    day: date = Field(default_factory=date.today)
    notes: Text = ""
    brand: Brand = Brand()
    switches: list[Switch] = []
    active: list[Name] = []
    vlans: dict[Vlan, Vlan] = {}
    ports: dict[Name, Name] = {}
    reviews: dict[str, Review] = {}


class Observation(NamedTuple):
    vlan: str
    location: str
    time: datetime


@lru_cache(maxsize=8192)
def vendor(prefix: str) -> str:
    if int(prefix[:2], 16) & 2:
        return ""
    try:
        return OUI(prefix.replace(":", "-")).registration().org
    except NotRegisteredError:
        return ""


def stamp(t: datetime) -> str:
    return t.astimezone().strftime("%d.%m.%Y %H:%M:%S")


def locations(items: list[Observation]) -> str:
    return ", ".join(
        sorted({f"{o.location} · VLAN {o.vlan}" if o.vlan else o.location for o in items})
    )


def evaluate(plan: Plan) -> dict:
    before = defaultdict(list)
    after = defaultdict(list)
    latest = defaultdict(list)
    ips = defaultdict(set)
    history = []
    warnings = []
    incomplete = False
    partial_before = False
    sides = defaultdict(set)
    names = set()
    for vlan in (*plan.vlans, *plan.vlans.values()):
        if int(vlan) > 4094:
            raise ValueError("VLAN muss zwischen 1 und 4094 liegen.")
    for sw in plan.switches:
        if (sw.name, sw.after) in names:
            raise ValueError("Switch-Name pro Seite nur einmal verwenden.")
        names.add((sw.name, sw.after))
        active = sw.stage in plan.active
        if active:
            sides[sw.stage].add(sw.after)
            if not sw.captures:
                if not sw.after:
                    partial_before = True
                incomplete = True
                warnings.append(f"{sw.name} · Erfassung ausstehend")
        captures = sorted(sw.captures, key=lambda c: c.time)
        for c in captures:
            data = parse(c)
            if not data.entries:
                raise ValueError(f"{sw.name} · Keine verwertbaren Einträge.")
            if (
                data.problems or data.skipped or data.duplicates or data.warnings or c.excluded
            ) and not c.accepted:
                raise ValueError("Ausgelassene Zeilen und Ports zuerst bestätigen.")
            c.format = data.format
            c.status = data.status
            excluded = set(c.excluded)
            kept = [e for e in data.entries if e.port not in excluded]
            if not kept:
                raise ValueError(f"{sw.name} · Alle Einträge ausgeschlossen.")
            current = c is captures[-1]
            history.append(
                dict(
                    name=sw.name,
                    after=sw.after,
                    stage=sw.stage,
                    time=stamp(c.time),
                    current=current,
                    format=c.format,
                    count=len(kept),
                    status=c.status,
                    skipped=len(data.problems)
                    + len(data.skipped)
                    + data.duplicates
                    + len(data.entries)
                    - len(kept),
                    excluded=", ".join(c.excluded),
                )
            )
            if not active:
                continue
            if data.problems:
                warnings.append(f"{sw.name} · {stamp(c.time)} · unvollständig")
                if not sw.after:
                    partial_before = True
                if current or not sw.after:
                    incomplete = True
            for mac, addresses in data.ips.items():
                ips[mac].update(addresses)
            for e in kept:
                obs = Observation(e.vlan, f"{sw.name}/{e.port}" if e.port else sw.name, c.time)
                (after if sw.after else before)[e.mac].append(obs)
                if sw.after and current:
                    latest[e.mac].append(obs)
    for stage in plan.active:
        if len(sides[stage]) != 2:
            if False not in sides[stage]:
                partial_before = True
            incomplete = True
            warnings.append(f"Etappe {stage} · Vorher oder Nachher fehlt")
    pending = sorted({s.stage for s in plan.switches} - set(plan.active))
    if pending:
        warnings.append("Noch offen · Etappen " + ", ".join(pending))
    rows = []
    for mac in sorted(before.keys() | after.keys()):
        old = before.get(mac, [])
        now = latest.get(mac, [])
        ever = after.get(mac, [])
        expected = {plan.vlans.get(o.vlan, o.vlan) for o in old}
        actual = {o.vlan for o in now if o.vlan}
        missing = expected - actual
        extra = actual - expected
        current_places = locations(now)
        all_places = locations(ever)
        first = stamp(min(o.time for o in ever)) if ever else ""
        last = stamp(max(o.time for o in ever)) if ever else ""
        for vlan in sorted({o.vlan for o in old} or {o.vlan for o in ever}):
            prior = [o for o in old if o.vlan == vlan]
            target = plan.vlans.get(vlan, vlan)
            ports = {plan.ports[o.location] for o in prior if o.location in plan.ports}
            matches = [o for o in ever if not target or not o.vlan or o.vlan == target]
            seen = [o for o in now if not target or not o.vlan or o.vlan == target]
            presence = not vlan or any(not o.vlan for o in now)
            if not old:
                status = "Unklar" if partial_before else "Neu"
                if not seen:
                    status = "Nicht mehr gesehen"
            elif not seen:
                if not now and incomplete:
                    status = "Unklar"
                elif len(extra) == len(missing) == 1:
                    status = "Anderes VLAN"
                elif incomplete or extra:
                    status = "Unklar"
                else:
                    status = "Fehlend"
            elif len({o.location for o in prior}) > 1 or len({o.location for o in seen}) > 1:
                status = "Unklar"
            elif extra and not missing and not presence:
                status = "Anderes VLAN"
            elif presence:
                status = "Vorhanden"
            elif ports and any(o.location not in ports for o in seen):
                status = "Anderer Port"
            else:
                status = "Korrekt"
            confirmed = [
                o
                for o in matches
                if (not target or o.vlan == target) and (not ports or o.location in ports)
            ]
            if status == "Unklar" and seen:
                cumulative = "Unklar"
            elif not prior:
                cumulative = "Unklar" if partial_before else "Neu"
            elif confirmed:
                cumulative = "Ja"
            elif presence or incomplete:
                cumulative = "Unklar"
            else:
                cumulative = "Nein"
            key = f"{mac}|{vlan}"
            # An accepted exception must not automatically resolve a later, different finding.
            review = plan.reviews.get(key)
            evidence = f"{status}|{target}|{sorted(ports)}|{current_places}"
            if review and not review.evidence:
                review.evidence = evidence
            changed = bool(review and review.evidence != evidence)
            if not review or changed:
                review = Review()
            rows.append(
                dict(
                    key=key,
                    evidence=evidence,
                    changed=changed,
                    mac=mac,
                    vendor=vendor(mac[:8]),
                    ips=sorted(ips.get(mac, ())),
                    old=locations(prior),
                    expected=target if prior and not presence else "",
                    port=", ".join(sorted(ports)),
                    now=current_places,
                    history=all_places,
                    lastBefore=stamp(max(o.time for o in prior)) if prior else "",
                    first=first,
                    last=last,
                    status=status,
                    cumulative=cumulative,
                    comment=review.comment,
                    state=review.state if status not in ("Korrekt", "Vorhanden") else "",
                )
            )
    return dict(
        rows=rows,
        counts=dict(Counter(r["status"] for r in rows)),
        history=history,
        warnings=warnings,
        unresolved=sum(r["state"] not in ("", "Geklärt") for r in rows),
    )
