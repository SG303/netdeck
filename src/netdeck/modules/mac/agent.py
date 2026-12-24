"""MAC comparison tools for AI agents (see netdeck/agent.py).

The API stores a plan as a whole. These tools load it, change one part and save
it with the revision the agent has seen. Raw captures are never sent back.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, BaseModel, Field

from netdeck.agent import Tools

from .parse import Format

API = "/api/m/mac"
SETTLED = ("Korrekt", "Vorhanden")

Side = Annotated[
    Literal["before", "after"], Field(description="before = old switch, after = new switch")
]
Raw = Annotated[
    str, Field(description="MAC table exactly as the switch printed it. Never retype or shorten.")
]
Arp = Annotated[str, Field(description="Optional ARP table, adds IP addresses")]
Excluded = Annotated[list[str], Field(description="Ports to leave out, e.g. uplinks")]
Accept = Annotated[
    bool,
    Field(description="Confirm skipped lines and excluded ports. Tell the user what is left out."),
]
Vlans = Annotated[dict[str, str] | None, Field(description="Old VLAN ID to new VLAN ID")]
Ports = Annotated[
    dict[str, str] | None,
    Field(description="Full port paths, old to new: {'Old/Gi1/0/1': 'New/GE1/0/2'}"),
]
Active = Annotated[
    list[str] | None, Field(description="Stages (Etappen) that count in the evaluation")
]


class Finding(BaseModel):
    key: str = Field(description="`key` from mac_results")
    state: Literal["Offen", "In Abklärung", "Geklärt"] | None = None
    comment: str | None = Field(default=None, description="Shown in customer reports")
    note: str | None = Field(default=None, description="Internal, never in reports")


def result(row: dict, plan: dict) -> dict:
    row = {k: v for k, v in row.items() if k != "evidence" and v not in ("", [], False)}
    if note := plan["reviews"].get(row["key"], {}).get("note"):
        row["note"] = note
    return row


def overview(saved: dict) -> dict:
    report = saved["report"]
    return {
        **{k: saved[k] for k in ("id", "revision", "status")},
        **{k: report[k] for k in ("counts", "unresolved", "warnings")},
    }


def register(tools: Tools) -> None:
    api = tools.api

    async def load(plan_id: int) -> dict:
        return await api("GET", f"{API}/plans/{plan_id}")

    async def store(plan_id: int, revision: int, plan: dict, **params: Any) -> dict:
        path = f"{API}/plans/{plan_id}"
        return overview(await api("PUT", path, plan, revision=revision, **params))

    @tools.read
    async def mac_plans() -> dict:
        """List the saved MAC migrations."""
        return {"plans": await api("GET", f"{API}/plans")}

    @tools.read
    async def mac_plan(plan_id: int) -> dict:
        """Read a MAC migration: switches, captures, mappings, counts and warnings.

        Read the single MAC addresses with mac_results.
        """
        saved = await load(plan_id)
        plan = saved["plan"]
        switches = [
            {**{k: v for k, v in s.items() if k != "captures"}, "captures": len(s["captures"])}
            for s in plan["switches"]
        ]
        fields = ("name", "customer", "day", "notes", "active", "vlans", "ports")
        return {
            **overview(saved),
            **{k: plan[k] for k in fields},
            "switches": switches,
            "captures": saved["report"]["history"],
        }

    @tools.read
    async def mac_results(
        plan_id: int,
        only_findings: Annotated[
            bool, Field(description="Leave out the statuses Korrekt and Vorhanden")
        ] = True,
        search: Annotated[str, Field(description="Part of a MAC, IP, port, VLAN or vendor")] = "",
        offset: Annotated[int, Field(ge=0)] = 0,
        limit: Annotated[int, Field(ge=1, le=500)] = 100,
    ) -> dict:
        """Read the comparison per MAC address: old and new location, VLAN, status, review.

        Fehlend can also mean that the entry aged out; it does not prove an outage.
        """
        saved = await load(plan_id)
        needle = search.strip().casefold()
        rows = [
            r
            for r in (result(r, saved["plan"]) for r in saved["report"]["rows"])
            if not (only_findings and r["status"] in SETTLED)
            and (not needle or needle in " ".join(map(str, r.values())).casefold())
        ]
        return {**overview(saved), "total": len(rows), "rows": rows[offset : offset + limit]}

    @tools.read
    async def mac_check_capture(
        raw: Raw,
        format: Format = "auto",
        arp: Arp = "",
        exclude_static: bool = False,
    ) -> dict:
        """Check how a MAC table is recognised, without saving it. Use this before saving.

        Shows format, problems, skipped lines and ports that look like uplinks.
        """
        source = {"raw": raw, "format": format, "arp": arp, "exclude_static": exclude_static}
        data = await api("POST", f"{API}/preview", {"source": source, "peers": []})
        return data | {"entries": len(data["entries"]), "sample": data["entries"][:10]}

    @tools.read
    async def mac_compare(
        before: Raw,
        after: Raw,
        vlans: Vlans = None,
        accept_skips: Accept = False,
        only_findings: bool = True,
        limit: Annotated[int, Field(ge=1, le=500)] = 100,
    ) -> dict:
        """Compare two MAC tables on the spot, without saving anything."""
        now = datetime.now(UTC).isoformat()
        plan = {
            "active": ["1"],
            "vlans": vlans or {},
            "reviews": {},
            "switches": [
                {
                    "name": name,
                    "after": side,
                    "captures": [{"raw": raw, "time": now, "accepted": accept_skips}],
                }
                for name, side, raw in (("Vorher", False, before), ("Nachher", True, after))
            ],
        }
        report = await api("POST", f"{API}/compare", plan)
        rows = [
            result(r, plan)
            for r in report["rows"]
            if not (only_findings and r["status"] in SETTLED)
        ]
        return {
            "counts": report["counts"],
            "warnings": report["warnings"],
            "total": len(rows),
            "rows": rows[:limit],
        }

    @tools.write
    async def mac_create_plan(
        name: str,
        customer: str = "",
        day: Annotated[date | None, Field(description="Day of the migration")] = None,
        notes: Annotated[str, Field(description="Internal notes")] = "",
    ) -> dict:
        """Create a MAC migration. Then add switches and their captures."""
        plan = {"name": name, "customer": customer, "notes": notes}
        # New plans start with the report branding from the settings, as in the UI.
        plan["brand"] = await api("GET", "/api/brand")
        if day:
            plan["day"] = day.isoformat()
        return overview(await api("POST", f"{API}/plans", plan))

    @tools.write
    async def mac_update_plan(
        plan_id: int,
        revision: int,
        name: str | None = None,
        customer: str | None = None,
        day: date | None = None,
        notes: str | None = None,
        active: Active = None,
        vlans: Vlans = None,
        ports: Ports = None,
    ) -> dict:
        """Change fields of a migration. Omitted fields stay; active, vlans, ports are replaced."""
        plan = (await load(plan_id))["plan"]
        changes = {
            "name": name,
            "customer": customer,
            "day": day and day.isoformat(),
            "notes": notes,
            "active": active,
            "vlans": vlans,
            "ports": ports,
        }
        plan |= {k: v for k, v in changes.items() if v is not None}
        return await store(plan_id, revision, plan)

    @tools.write
    async def mac_add_switch(
        plan_id: int,
        revision: int,
        name: str,
        side: Side,
        stage: Annotated[str, Field(description="Etappe, '1' if there is only one")] = "1",
        peer: Annotated[
            str, Field(description="For an old switch: name of the new switch replacing it")
        ] = "",
    ) -> dict:
        """Add a switch or stack to a migration."""
        plan = (await load(plan_id))["plan"]
        plan["switches"].append(
            {"name": name, "after": side == "after", "stage": stage, "peer": peer, "captures": []}
        )
        return await store(plan_id, revision, plan)

    @tools.write
    async def mac_add_capture(
        plan_id: int,
        revision: int,
        switch: str,
        side: Side,
        raw: Raw,
        format: Format = "auto",
        arp: Arp = "",
        exclude_static: bool = False,
        excluded: Excluded = [],  # noqa: B006
        accept_skips: Accept = False,
        time: Annotated[
            AwareDatetime | None,
            Field(description="When the table was captured, with time zone. Default: now"),
        ] = None,
    ) -> dict:
        """Save a MAC table for a switch. Saved captures are never changed afterwards.

        Check it with mac_check_capture first. For very large tables ask the user to
        paste them in netdeck.
        """
        plan = (await load(plan_id))["plan"]
        after = side == "after"
        found = next(
            (s for s in plan["switches"] if s["name"] == switch and s["after"] == after), None
        )
        if not found:
            raise tools.error(f"No switch {switch!r} on side {side}. Add it with mac_add_switch.")
        # As in the UI, the first capture of a new switch starts the evaluation of its stage.
        stage = found["stage"]
        first = after and not any(
            s["captures"] for s in plan["switches"] if s["after"] and s["stage"] == stage
        )
        if first and stage not in plan["active"]:
            plan["active"].append(stage)
        found["captures"].append(
            {
                "raw": raw,
                "format": format,
                "arp": arp,
                "exclude_static": exclude_static,
                "excluded": excluded,
                "accepted": accept_skips,
                "time": (time or datetime.now(UTC)).isoformat(),
            }
        )
        return await store(plan_id, revision, plan)

    @tools.write
    async def mac_review(plan_id: int, revision: int, findings: list[Finding]) -> dict:
        """Set review state, customer comment or internal note of findings. Omitted parts stay."""
        saved = await load(plan_id)
        plan = saved["plan"]
        rows = {r["key"]: r for r in saved["report"]["rows"]}
        for finding in findings:
            row = rows.get(finding.key)
            if not row:
                raise tools.error(f"No finding {finding.key!r}. Read mac_results again.")
            # A review of an earlier, different finding does not carry over.
            review = {} if row["changed"] else plan["reviews"].get(finding.key, {})
            changes = finding.model_dump(exclude={"key"}, exclude_none=True)
            plan["reviews"][finding.key] = review | changes | {"evidence": row["evidence"]}
        return await store(plan_id, revision, plan)

    @tools.write
    async def mac_close_plan(
        plan_id: int,
        revision: int,
        confirm: Annotated[
            bool, Field(description="Close despite open findings or warnings, if the user agreed")
        ] = False,
    ) -> dict:
        """Close a migration and freeze its report. Only when the user asks for it."""
        plan = (await load(plan_id))["plan"]
        return await store(plan_id, revision, plan, close=True, confirm=confirm)

    @tools.write
    async def mac_reopen_plan(plan_id: int, revision: int) -> dict:
        """Reopen a closed migration. Only when the user asks for it."""
        return overview(await api("POST", f"{API}/plans/{plan_id}/reopen", revision=revision))
