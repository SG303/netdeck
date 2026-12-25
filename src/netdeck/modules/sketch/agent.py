"""Sketch tools for AI agents (see netdeck/agent.py)."""

from __future__ import annotations

import secrets
import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from netdeck.agent import Tools

from .drawing import Drawing, DrawingError
from .style import Style

API = "/api/m/sketch"
MANY = 200

Color = Literal["none", "gray", "red", "orange", "yellow", "green", "blue", "violet"]
Position = Annotated[
    float | None,
    Field(description="Top left corner in pixels, y grows downwards. Omit both: placed for you."),
]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Device(Strict):
    id: Annotated[
        str, Field(pattern=r"^[\w.-]{1,40}$", description="Short, unique name for links, e.g. fw1")
    ]
    text: Annotated[
        str, Field(max_length=300, description="Shown in the box. \\n starts a new line.")
    ]
    shape: Annotated[
        Literal["rectangle", "ellipse", "diamond"],
        Field(description="ellipse for clouds and networks"),
    ] = "rectangle"
    color: Annotated[Color | None, Field(description="Override the default fill color")] = None
    level: Annotated[
        int | None,
        Field(
            ge=0,
            le=50,
            description="Row from the top (0). Same role, same row. Omit to derive it from links.",
        ),
    ] = None
    x: Position = None
    y: Position = None


class Link(Strict):
    from_: Annotated[
        str, Field(alias="from", description="Device ID, the upper one (closer to the internet)")
    ]
    to: Annotated[str, Field(description="Device ID")]
    text: Annotated[str, Field(max_length=200, description="Short, e.g. LACP or Gi1/0/1")] = ""
    arrow: Annotated[
        Literal["", "to", "from", "both"] | None, Field(description="Override default arrowheads")
    ] = None
    style: Annotated[
        Literal["solid", "dashed", "dotted"] | None,
        Field(description="dashed for planned or backup"),
    ] = None


class Text(Strict):
    text: Annotated[str, Field(min_length=1, max_length=2000)]
    x: Position = None
    y: Position = None


class Change(Strict):
    id: Annotated[str, Field(description="ID of a device, link or text from sketch_get")]
    text: Annotated[str | None, Field(max_length=2000)] = None
    color: Color | None = None
    x: Position = None
    y: Position = None


Devices = Annotated[list[Device], Field(max_length=MANY)]
Links = Annotated[list[Link], Field(max_length=2 * MANY)]
Texts = Annotated[list[Text], Field(max_length=MANY, description="Remarks outside of devices")]


def plain(items: list[BaseModel]) -> list[dict]:
    return [item.model_dump(by_alias=True) for item in items]


def register(tools: Tools) -> None:
    api = tools.api

    def answer(entry: dict, drawing: Drawing) -> dict:
        fields = ("id", "title", "customer", "revision", "created", "modified")
        return {k: entry[k] for k in fields} | drawing.describe()

    @tools.read
    async def sketch_search(
        query: Annotated[
            str, Field(description="Words in title, customer or drawing, all must occur. '' = all")
        ] = "",
        customer: str = "",
        limit: Annotated[int, Field(ge=1, le=500)] = 50,
    ) -> dict:
        """Search or list sketches, newest change first. Read one with sketch_get."""
        found = await api("GET", f"{API}/entries", q=query, customer=customer, limit=limit)
        items = [{k: s[k] for k in ("id", "title", "customer", "modified")} for s in found]
        return {"total": len(items), "items": items}

    @tools.read
    async def sketch_get(sketch_id: str) -> dict:
        """Read a sketch as devices, links and texts, with positions in pixels.

        shape: rectangle, ellipse, diamond, icon (from the library), image or frame. inside:
        the device lies within that one. from/to of a link is null where it ends in the open.
        other counts what has no meaning here, such as freehand strokes (see sketch_image).
        """
        entry = await api("GET", f"{API}/entries/{sketch_id}")
        return answer(entry, Drawing(entry["scene"]["elements"]))

    @tools.read
    async def sketch_image(sketch_id: str):
        """Show a sketch as a picture, including freehand strokes and pasted screenshots."""
        card = await api("GET", f"{API}/entries/{sketch_id}/card")
        if not card["preview"]:
            raise tools.error(
                "There is no picture of the current state yet. netdeck draws it as soon as the "
                "user opens the sketch, the overview or a note with it. Use sketch_get."
            )
        return await tools.image(f"{API}/entries/{sketch_id}/preview/{card['modified']}")

    @tools.write
    async def sketch_create(
        title: str,
        devices: Devices,
        links: Links = [],  # noqa: B006 -- a default for the tool schema, never changed
        texts: Texts = [],  # noqa: B006
        customer: str = "",
        new_style: Style | None = None,
    ) -> dict:
        """Draw a new sketch from devices and links.

        Use new_style only for explicit overrides of the saved style for new elements.
        netdeck arranges it from top to bottom, for example internet, firewall, core, access.
        Leave out positions unless the user wants a certain arrangement. Keep a sketch below
        about 25 devices; draw an overview and details instead of one large sketch.
        """
        if not devices and not texts:
            raise tools.error("A sketch needs at least one device or text.")
        drawing = Drawing([], await api("GET", f"{API}/style") | (new_style or {}))
        try:
            drawing.add(plain(devices), plain(links), plain(texts))
        except DrawingError as exc:
            raise tools.error(str(exc)) from exc
        data = {
            "id": str(uuid.uuid4()),
            "title": title,
            "customer": customer,
            "elements": drawing.elements,
            "app_state": {"viewBackgroundColor": "#ffffff"},
            "session": f"agent-{secrets.token_hex(8)}",
            "client": "agent",
        }
        return answer(await api("POST", f"{API}/entries", data), drawing)

    @tools.write
    async def sketch_change(
        sketch_id: str,
        revision: Annotated[int, Field(description="From sketch_get")],
        add_devices: Devices = [],  # noqa: B006
        add_links: Links = [],  # noqa: B006
        add_texts: Texts = [],  # noqa: B006
        update: Annotated[
            list[Change],
            Field(
                max_length=MANY,
                description="Text ('' clears it), color or position. Omitted fields stay.",
            ),
        ] = [],  # noqa: B006
        remove: Annotated[
            list[str],
            Field(
                max_length=MANY,
                description="IDs to take out, a device with its links. Only if the user asked.",
            ),
        ] = [],  # noqa: B006
        title: str | None = None,
        customer: str | None = None,
        new_style: Style | None = None,
    ) -> dict:
        """Change a sketch. What you do not name stays exactly where it is.

        Use new_style only for explicit overrides of the saved style for new elements.
        New devices go to a free place next to what they are linked to. Move existing devices
        only if the user asks for it. add_links can use existing and new device IDs. netdeck
        keeps the state before the change; the user can bring it back under Ältere Stände.
        """
        entry = await api("GET", f"{API}/entries/{sketch_id}")
        if entry["revision"] != revision:
            raise tools.error(
                f"The sketch has changed since you read it (revision {entry['revision']}). "
                "Read it again with sketch_get."
            )
        scene = entry["scene"]
        drawing = Drawing(scene["elements"], await api("GET", f"{API}/style") | (new_style or {}))
        try:
            if remove:
                drawing.remove(remove)
            for change in update:
                drawing.update(change.id, change.model_dump(exclude={"id"}))
            drawing.add(plain(add_devices), plain(add_links), plain(add_texts))
        except DrawingError as exc:
            raise tools.error(str(exc)) from exc
        data = {
            "title": entry["title"] if title is None else title,
            "customer": entry["customer"] if customer is None else customer,
            "elements": drawing.elements,
            "app_state": scene["appState"],
            "files": {file: image["name"] for file, image in scene["files"].items()},
            "revision": revision,
            "session": f"agent-{secrets.token_hex(8)}",
            "client": "agent",
            "agent": True,
        }
        return answer(await api("PUT", f"{API}/entries/{sketch_id}", data), drawing)
