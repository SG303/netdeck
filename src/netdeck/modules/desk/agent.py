"""Desk tools for AI agents (see netdeck/agent.py)."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Literal

from pydantic import Field

from netdeck.agent import Tools

API = "/api/m/desk"
CLIENT = {"client": "agent"}
FIELDS = (
    "title",
    "type",
    "customer",
    "ticket",
    "person",
    "status",
    "project",
    "in_project",
    "starred",
    "follow_up",
    "body",
)

Status = Annotated[
    Literal["active", "closed", "open", "waiting", "done"] | None,
    Field(description="Notes: active or closed. Task notes: open, waiting or done."),
]
Project = Annotated[
    str | None, Field(description="ID of the project note this entry belongs to ('' for none).")
]
FollowUp = Annotated[
    date | None, Field(description="Follow-up date, only for task notes with status waiting.")
]
Line = Annotated[int, Field(description="`line` from desk_tasks.")]
Expected = Annotated[str, Field(description="`expected` from desk_tasks: the exact line text.")]


def brief(entry: dict) -> dict:
    """The answer to a change: everything but the body the agent already knows."""
    return {k: v for k, v in entry.items() if k != "body"}


def register(tools: Tools) -> None:
    api = tools.api

    async def store_body(entry: dict, revision: int, body: str) -> dict:
        if entry["body"].strip() and not body.strip():
            raise tools.error("An entry cannot be emptied here. Ask the user to do it in netdeck.")
        if entry["kind"] == "daily":
            path = f"{API}/daily/{entry['date']}"
            data = {"id": entry["id"], "revision": revision, "body": body}
        else:
            path = f"{API}/entries/{entry['id']}"
            data = {k: entry[k] for k in FIELDS} | {"revision": revision, "body": body}
        return brief(await api("PUT", path, data | CLIENT))

    @tools.read
    async def desk_search(
        query: Annotated[
            str, Field(description="Words that must all occur, 3+ characters each. '' lists all.")
        ] = "",
        kind: Literal["", "note", "task", "daily"] = "",
        status: Annotated[str, Field(description="active, closed, open, waiting or done")] = "",
        customer: str = "",
        type: str = "",
        project: Annotated[str, Field(description="ID of a project note: it and its members")] = "",
        limit: Annotated[int, Field(ge=1, le=500)] = 50,
    ) -> dict:
        """Search or list Desk notes, task notes and daily notes, newest change first.

        Daily notes only appear with a query or kind=daily. Read the text with desk_get.
        """
        found = await api(
            "GET",
            f"{API}/entries",
            q=query,
            kind=kind,
            status=status,
            customer=customer,
            type=type,
            project=project,
        )
        items = found["items"]
        for item in items:
            del item["title_marks"]
            item["excerpt"] = "".join(part["text"] for part in item["excerpt"])
        return {"total": len(items), "hint": found["hint"], "items": items[:limit]}

    @tools.read
    async def desk_get(entry_id: str) -> dict:
        """Read one Desk entry with its Markdown body, fields, members and revision."""
        return await api("GET", f"{API}/entries/{entry_id}")

    @tools.read
    async def desk_get_daily(
        day: Annotated[date | None, Field(description="Default: today")] = None,
    ) -> dict:
        """Read the daily note of a day."""
        day = day or date.today()
        entry = await api("GET", f"{API}/daily/{day}")
        return entry or {"date": day.isoformat(), "exists": False}

    async def task_list(include_done: bool) -> list[dict]:
        view = await api("GET", f"{API}/tasks", closed=include_done)
        entries = {e["id"]: e for e in view["entries"]}
        out: list[dict] = []
        for row in view["rows"]:
            host = entries[row["entry"]]
            task: dict[str, Any]
            if row["kind"] == "line":
                done, owner = row["done"], host
                task = {
                    "kind": "line",
                    "entry_id": host["id"],
                    "line": row["line"],
                    "expected": row["raw"],
                    "text": row["text"],
                    "done": done,
                    "date": row["date"],
                    "starred": row["starred"],
                }
            else:
                owner = entries[row["task"]]
                done = owner["status"] == "done"
                task = {
                    "kind": "task",
                    "entry_id": owner["id"],
                    "revision": owner["revision"],
                    "text": owner["title"],
                    "status": owner["status"],
                    "follow_up": owner["follow_up"],
                    "starred": owner["starred"],
                }
            if done and not include_done:
                continue
            out.append(
                task
                | {
                    "group": row["group"],
                    "days": row["days"],
                    "customer": owner["customer"] or host["customer"],
                    "note": host["title"],
                    "phase": row["phase"],
                }
            )
        return out

    @tools.read
    async def desk_tasks(
        customer: str = "",
        include_done: Annotated[
            bool, Field(description="Also done tasks and tasks in closed notes")
        ] = False,
    ) -> dict:
        """List tasks. kind=line is a checkbox line in a note, kind=task a task note.

        group: due (date reached), focus (starred), planned (hidden from the user until its
        date), stale (unchanged for 14+ days, see days), open or done. A line gets a date
        with ' ⏳ YYYY-MM-DD' at its end (desk_edit_text), a task note with follow_up.
        Change a line with desk_check_line, a task note with desk_update.
        """
        name = customer.strip().casefold()
        out = [
            t for t in await task_list(include_done) if not name or t["customer"].casefold() == name
        ]
        return {"total": len(out), "tasks": out}

    @tools.read
    async def desk_dashboard() -> dict:
        """Today's overview: due, focus and stale tasks, project progress, recent notes."""
        out = await api("GET", f"{API}/dashboard")
        listed = await task_list(False)
        return out | {
            group: [t for t in listed if t["group"] == group] for group in ("due", "focus", "stale")
        }

    @tools.read
    async def desk_choices() -> dict:
        """Known customers, active projects (with IDs) and note types for new entries."""
        return {
            "customers": await api("GET", f"{API}/customers"),
            "projects": await api("GET", f"{API}/projects"),
            "types": (await api("GET", f"{API}/settings"))["types"],
        }

    @tools.read
    async def desk_image(
        name: Annotated[str, Field(description="File name from an images/<name> reference")],
    ):
        """Show an image of a note."""
        return await tools.image(f"{API}/images/{name}")

    @tools.write
    async def desk_create(
        title: str,
        kind: Annotated[
            Literal["note", "task"], Field(description="task = a task note with status")
        ] = "note",
        body: Annotated[
            str, Field(description="Markdown. '- [ ] text' lines are tasks, headings phases.")
        ] = "",
        type: Annotated[str, Field(description="Only for notes, see desk_choices")] = "",
        customer: str = "",
        ticket: str = "",
        person: str = "",
        status: Status = None,
        project: Annotated[bool, Field(description="Make the note a project")] = False,
        in_project: Project = None,
        starred: Annotated[bool, Field(description="Focus, only for task notes")] = False,
        follow_up: FollowUp = None,
    ) -> dict:
        """Create a note or a task note. Use the customer spelling from desk_choices."""
        data = {
            "kind": kind,
            "title": title,
            "body": body,
            "type": type,
            "customer": customer,
            "ticket": ticket,
            "person": person,
            "status": status,
            "project": project,
            "in_project": in_project,
            "starred": starred,
            "follow_up": follow_up and follow_up.isoformat(),
        }
        return brief(await api("POST", f"{API}/entries", data | CLIENT))

    @tools.write
    async def desk_update(
        entry_id: str,
        revision: int,
        title: str | None = None,
        type: str | None = None,
        customer: str | None = None,
        ticket: str | None = None,
        person: str | None = None,
        status: Status = None,
        project: bool | None = None,
        in_project: Project = None,
        starred: bool | None = None,
        follow_up: FollowUp = None,
    ) -> dict:
        """Change fields of a note or task note. Omitted fields stay, '' clears a text field.

        Complete a task note with status=done. Change the text with desk_edit_text.
        """
        entry = await api("GET", f"{API}/entries/{entry_id}")
        changes = {
            "title": title,
            "type": type,
            "customer": customer,
            "ticket": ticket,
            "person": person,
            "status": status,
            "project": project,
            "in_project": in_project,
            "starred": starred,
            "follow_up": follow_up and follow_up.isoformat(),
        }
        data = {k: entry[k] for k in FIELDS} | {k: v for k, v in changes.items() if v is not None}
        path = f"{API}/entries/{entry_id}"
        return brief(await api("PUT", path, data | {"revision": revision} | CLIENT))

    @tools.write
    async def desk_edit_text(
        entry_id: str,
        revision: int,
        old_text: Annotated[
            str, Field(description="Exact text, must occur exactly once. '' appends at the end.")
        ],
        new_text: str,
    ) -> dict:
        """Replace one passage in the Markdown body of a note, task note or daily note."""
        entry = await api("GET", f"{API}/entries/{entry_id}")
        body = entry["body"]
        if old_text:
            if (count := body.count(old_text)) != 1:
                raise tools.error(f"old_text occurs {count} times, it must occur exactly once.")
            body = body.replace(old_text, new_text)
        else:
            body = append(body, new_text)
        return await store_body(entry, revision, body)

    @tools.write
    async def desk_append_daily(
        text: Annotated[str, Field(description="Markdown lines, e.g. '- [ ] Offerte senden'")],
        day: Annotated[date | None, Field(description="Default: today")] = None,
    ) -> dict:
        """Add text at the end of a daily note. Creates the note if the day has none."""
        if not text.strip():
            raise tools.error("text is empty.")
        day = day or date.today()
        entry = await api("GET", f"{API}/daily/{day}")
        if entry:
            return await store_body(entry, entry["revision"], append(entry["body"], text))
        return brief(await api("PUT", f"{API}/daily/{day}", {"body": text} | CLIENT))

    @tools.write
    async def desk_check_line(
        entry_id: str,
        line: Line,
        expected: Expected,
        op: Annotated[
            Literal["toggle", "star"],
            Field(description="toggle flips done, star flips the focus star"),
        ] = "toggle",
    ) -> dict:
        """Check off (or reopen) or star a checkbox line."""
        data = {"line": line, "expected": expected, "op": op}
        return brief(await api("POST", f"{API}/entries/{entry_id}/lines", data | CLIENT))

    @tools.write
    async def desk_add_task(
        entry_id: str,
        text: str,
        heading: Annotated[
            str, Field(description="Exact heading line, e.g. '## Vorbereitung'. '' = before any.")
        ] = "",
    ) -> dict:
        """Add a checkbox line to a note, at the end of the section under a heading."""
        at = -1
        if heading:
            lines = (await api("GET", f"{API}/entries/{entry_id}"))["body"].split("\n")
            if lines.count(heading) != 1:
                raise tools.error(f"heading occurs {lines.count(heading)} times, need exactly 1.")
            at = lines.index(heading)
        data = {"heading": at, "expected": heading, "text": text}
        return brief(await api("POST", f"{API}/entries/{entry_id}/add", data | CLIENT))

    @tools.write
    async def desk_promote_line(entry_id: str, line: Line, expected: Expected) -> dict:
        """Turn a checkbox line into a task note; the line becomes a link to it."""
        data = {"line": line, "expected": expected}
        done = await api("POST", f"{API}/entries/{entry_id}/promote", data | CLIENT)
        return {"task": brief(done["task"]), "note": brief(done["note"])}


def append(body: str, text: str) -> str:
    return body + ("\n" if body and not body.endswith("\n") else "") + text
