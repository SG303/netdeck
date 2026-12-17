"""Typed optional inventory attributes. Device values describe one unit in a group."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Key = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{32}$")]
Count = Annotated[int, Field(ge=0, le=10_000_000)]
Amount = Annotated[float, Field(ge=0, le=100_000_000)]
Percent = Annotated[float, Field(ge=0, le=1000)]
ObjectKind = Literal[
    "building", "floor", "room", "rack", "switch", "access_point", "device", "interface", "link"
]
EQUIPMENT = {"switch", "access_point", "device"}
LEVELS = {
    "building": 1,
    "floor": 2,
    "room": 3,
    "rack": 4,
    "switch": 5,
    "device": 5,
    "access_point": 5,
    "interface": 6,
    "link": 6,
}


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_max_length=32000, allow_inf_nan=False)


class Margins(Record):
    ports: Percent = 20
    poe: Percent = 20
    space: Percent = 20


class Plan(Record):
    margins: Margins = Margins()
    growth: Percent = 0
    population: Literal["inventory", "answers", "manual"] = "inventory"
    managed: Literal["inventory", "answers", "manual"] = "inventory"
    nac_count: Count | None = None
    managed_count: Count | None = None
    license_model: Literal["unknown", "endpoint", "managed"] = "unknown"
    per_license: Annotated[int, Field(ge=1, le=1000000)] = 1


class Correction(Record):
    value: Count
    reason: Annotated[str, StringConstraints(pattern=r"\S")]


class Details(Record):
    notes: str = ""
    action: Literal["reuse", "replace", "expand", "remove", "open"] = "open"
    # Per-unit data. A shared port group uses one physical connection per position.
    manufacturer: str = ""
    model: str = ""
    serial: str = ""
    software: str = ""
    year: Annotated[int, Field(ge=1900, le=2200)] | None = None
    lifecycle: str = ""
    ports: Count | None = None
    used: Count | None = None
    speed: str = ""
    budget: Amount | None = None
    load: Amount | None = None
    uplinks: Count | None = None
    optics: str = ""
    stack: str = ""
    psu: str = ""
    height: Count | None = None
    position: Count | None = None
    watts: Amount | None = None
    connections: Count | None = None
    shared: str = ""
    split_group: Key | None = None
    poe: Amount | None = None
    managed: bool | None = None
    nac: bool | None = None
    # Link endpoints are stable object ids. The second end can be at another site.
    a: Key | None = None
    b: Key | None = None
    port_a: str = ""
    port_b: str = ""
    media: str = ""
    connector_a: str = ""
    connector_b: str = ""
    optic_a: str = ""
    optic_b: str = ""
    fibers: Count | None = None
    reserved: Count | None = None
    length: Amount | None = None
    redundant: str = ""
    path: str = ""
    report: Literal["yes", "no", "open"] = "open"
    condition: str = ""
    supply: Literal["reuse", "customer", "new", "open"] = "open"
    uplink: bool = True
    # Rack measurements and independent planning inputs.
    strategy: (
        Literal["like", "patched", "used", "outlets", "manual", "inventory", "profile"] | None
    ) = None
    evidence: str = ""
    demand: Count | None = None
    additional: Count | None = None
    capacity: Count | None = None
    poe_source: Literal["manual", "inventory", "profile"] = "inventory"
    poe_demand: Amount | None = None
    space: Count | None = None
    units: Count | None = None
    power: Amount | None = None
    power_demand: Amount | None = None
    required_uplinks: Count | None = None
    growth: Percent | None = None
    port_margin: Percent | None = None
    poe_margin: Percent | None = None
    space_margin: Percent | None = None
    corrections: dict[Literal["ports", "poe", "space", "power", "uplinks"], Correction] = {}


class Item(Record):
    site: Key
    kind: ObjectKind
    name: Annotated[str, StringConstraints(min_length=1, max_length=180, pattern=r"\S")]
    parent: Key | None = None
    rack: Key | None = None
    fibers: list[Key] = []
    quantity: Annotated[int, Field(ge=1, le=1000000)] = 1
    details: Details = Details()

    @model_validator(mode="after")
    def valid_item(self):
        if self.quantity > 1 and (self.kind not in EQUIPMENT | {"link"} or self.details.serial):
            raise ValueError("Seriennummern benötigen ein Einzelgerät.")
        if self.kind == "link":
            d = self.details
            if d.a and d.a == d.b:
                raise ValueError("Beide Verbindungsenden sind identisch.")
            if (d.used or 0) + (d.reserved or 0) > (
                d.fibers if d.fibers is not None else self.quantity
            ):
                raise ValueError("Belegte und reservierte Verbindungen übersteigen den Bestand.")
        if (
            self.kind == "switch"
            and self.details.ports is not None
            and (self.details.used or 0) > self.details.ports
        ):
            raise ValueError("Mehr belegte Ports als vorhanden.")
        return self


def check_objects(sites, objects):
    if sites.keys() & objects.keys() or any(o["site"] not in sites for o in objects.values()):
        raise ValueError("Ungültige Standortzuordnung.")
    for obj in objects.values():
        parent = obj.get("parent") or obj.get("rack")
        if obj.get("rack") and (obj.get("parent") or obj["kind"] not in EQUIPMENT):
            raise ValueError("Ungültige Rackzuordnung.")
        if parent:
            target = objects.get(parent)
            if (
                not target
                or target["site"] != obj["site"]
                or LEVELS[target["kind"]] >= LEVELS[obj["kind"]]
                or obj.get("rack")
                and target["kind"] != "rack"
                or obj.get("parent")
                and obj["kind"] in EQUIPMENT
                and target["kind"] == "rack"
            ):
                raise ValueError("Ungültige Hierarchie oder Standortzuordnung.")
        for key in obj["fibers"]:
            target = objects.get(key)
            if (
                obj["kind"] != "switch"
                or not target
                or target["kind"] != "link"
                or target["site"] != obj["site"]
            ):
                raise ValueError("Ungültige Uplink-Zuordnung.")
        for end in ("a", "b"):
            ref = obj["details"].get(end)
            if ref and (
                obj["kind"] != "link" or ref not in objects or objects[ref]["kind"] == "link"
            ):
                raise ValueError("Ungültiger Endpunkt der Verbindung.")
