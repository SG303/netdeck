"""Ping monitor tools for AI agents (see netdeck/agent.py)."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from netdeck.agent import Tools

API = "/api/m/ping"

Content = Annotated[
    str,
    Field(
        description="format=paste: one target per line as '<IP or hostname> [name] [tcp-port]'; "
        "ranges (192.0.2.10-50) and networks up to /22 work. csv and sshawk: the file content."
    ),
]
Format = Literal["paste", "csv", "sshawk"]
AcceptSkips = Annotated[
    bool, Field(description="Leave out invalid and duplicate lines. Tell the user which ones.")
]


def register(tools: Tools) -> None:
    api = tools.api

    @tools.read
    async def ping_sessions() -> dict:
        """List all ping sessions with status and counts.

        Counts after the baseline: missing = was reachable, is not now; back = reachable
        again; before = was already unreachable; open = added later, not decided yet.
        """
        return await api("GET", f"{API}/summary")

    @tools.read
    async def ping_session(
        session_id: int,
        group: Annotated[
            Literal["", "missing", "back", "before", "open", "prep_up", "prep_down", "prep_open"],
            Field(description="Only targets of this group (prep_* before the baseline)"),
        ] = "",
        events: Annotated[bool, Field(description="Include the event history")] = False,
    ) -> dict:
        """Read a ping session: targets with state, outages and response time, and gaps."""
        data = await api("GET", f"{API}/sessions/{session_id}")
        del data["timeline"]
        if not events:
            del data["events"]
        if group:
            data["targets"] = [t for t in data["targets"] if t["group"] == group]
        return data

    @tools.read
    async def ping_check_targets(
        content: Content, format: Format = "paste", session_id: int | None = None
    ) -> dict:
        """Check a target list without saving it. Use this before creating or extending."""
        data = {"format": format, "content": content, "session_id": session_id}
        return await api("POST", f"{API}/parse", data)

    @tools.write
    async def ping_create_session(
        name: str,
        content: Content,
        format: Format = "paste",
        customer: str = "",
        interval_s: Annotated[int, Field(ge=1, le=60)] = 1,
        accept_skips: AcceptSkips = False,
    ) -> dict:
        """Create a ping session. It starts probing all targets on the network at once."""
        return await api(
            "POST",
            f"{API}/sessions",
            {
                "name": name,
                "customer": customer,
                "format": format,
                "content": content,
                "interval_s": interval_s,
                "accept_skips": accept_skips,
            },
        )

    @tools.write
    async def ping_update_session(
        session_id: int,
        name: str | None = None,
        customer: str | None = None,
        sound: bool | None = None,
        notify: bool | None = None,
    ) -> dict:
        """Change name, customer, sound or notifications. Omitted fields stay."""
        data = {"name": name, "customer": customer, "sound": sound, "notify": notify}
        return await api("PATCH", f"{API}/sessions/{session_id}", data)

    @tools.write
    async def ping_add_targets(
        session_id: int,
        content: Content,
        format: Format = "paste",
        accept_skips: AcceptSkips = False,
    ) -> dict:
        """Add targets to an open ping session."""
        data = {"format": format, "content": content, "accept_skips": accept_skips}
        return await api("POST", f"{API}/sessions/{session_id}/targets", data)

    @tools.final
    async def ping_capture_baseline(session_id: int) -> dict:
        """Record which targets are reachable now, shortly before the change.

        Possible once per session and cannot be undone. Only when the user asks for it.
        """
        return await api("POST", f"{API}/sessions/{session_id}/baseline")

    @tools.final
    async def ping_close_session(session_id: int) -> dict:
        """End monitoring and freeze the session. It cannot be reopened.

        Only when the user asks for it.
        """
        return await api("POST", f"{API}/sessions/{session_id}/close")
