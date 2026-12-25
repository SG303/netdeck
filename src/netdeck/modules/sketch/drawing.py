"""Between a drawing and what it means: devices, links and texts.

An agent describes a topology, `Drawing` turns it into Excalidraw elements and back.
Nothing here moves an element that is already placed unless it is told a new position.
"""

from __future__ import annotations

import math
import secrets
import time
from collections import Counter

from .style import Style

FONT = 5  # Excalifont, as for text typed by hand
LINE = 1.25
SIZE, SMALL = 20, 16
MIN_WIDTH, MIN_HEIGHT = 160, 70
GAP_X, GAP_Y = 60, 110
CLEAR = 40  # free space around something placed next to existing elements
ROW = 10  # devices side by side before a row is split
COLORS = {
    "none": "#ffffff",
    "gray": "#e9ecef",
    "red": "#ffc9c9",
    "orange": "#ffd8a8",
    "yellow": "#ffec99",
    "green": "#b2f2bb",
    "blue": "#a5d8ff",
    "violet": "#d0bfff",
}
SHAPES = ("rectangle", "ellipse", "diamond")
LINES = ("arrow", "line")

Box = tuple[float, float, float, float]  # x, y, width, height


class DrawingError(ValueError):
    """Something in the request does not fit the drawing; the text is for the agent."""


# Geometry ---------------------------------------------------------------------


def text_size(text: str, size: float) -> tuple[float, float]:
    """An estimate: only the browser has the font. Text is centred, so a little off is fine."""
    width = {**dict.fromkeys("ijlItf.,:;'|!()[]/ ", 0.34), **dict.fromkeys("mwMW@%", 0.86)}
    lines = text.split("\n")
    return (
        max(sum(width.get(c, 0.58) for c in line) for line in lines) * size,
        len(lines) * size * LINE,
    )


def wrap(text: str, size: float, limit: float = 240) -> str:
    out = []
    for line in text.split("\n"):
        current = ""
        for word in line.split():
            longer = f"{current} {word}".strip()
            if current and text_size(longer, size)[0] > limit:
                out.append(current)
                current = word
            else:
                current = longer
        out.append(current)
    return "\n".join(out)


def box_size(text: str, shape: str, size: float = SIZE) -> tuple[float, float]:
    width, height = text_size(wrap(text, size), size)
    # Only the middle of an ellipse or a diamond has room for text.
    factor = {"rectangle": 1.0, "ellipse": 1.42, "diamond": 2.0}[shape]
    return (
        max(MIN_WIDTH, round(width * factor + 40)),
        max(MIN_HEIGHT, round(height * factor + 30)),
    )


def center(box: Box) -> tuple[float, float]:
    return box[0] + box[2] / 2, box[1] + box[3] / 2


def union(boxes: list[Box]) -> Box:
    x, y = min(b[0] for b in boxes), min(b[1] for b in boxes)
    return (
        x,
        y,
        max(b[0] + b[2] for b in boxes) - x,
        max(b[1] + b[3] for b in boxes) - y,
    )


def overlaps(a: Box, b: Box, clear: float = 0) -> bool:
    return (
        a[0] < b[0] + b[2] + clear
        and b[0] < a[0] + a[2] + clear
        and a[1] < b[1] + b[3] + clear
        and b[1] < a[1] + a[3] + clear
    )


def contains(outer: Box, inner: Box) -> bool:
    return (
        outer[0] <= inner[0]
        and outer[1] <= inner[1]
        and outer[0] + outer[2] >= inner[0] + inner[2]
        and outer[1] + outer[3] >= inner[1] + inner[3]
    )


def distance(box: Box, x: float, y: float) -> float:
    dx = max(box[0] - x, 0, x - box[0] - box[2])
    dy = max(box[1] - y, 0, y - box[1] - box[3])
    return math.hypot(dx, dy)


def crosses(a: tuple[float, float], b: tuple[float, float], box: Box) -> bool:
    """Whether the line from a to b runs through the box."""
    low, high = 0.0, 1.0
    for start, end, near, far in (
        (a[0], b[0], box[0], box[0] + box[2]),
        (a[1], b[1], box[1], box[1] + box[3]),
    ):
        if start == end:
            if not near <= start <= far:
                return False
            continue
        first, last = sorted(((near - start) / (end - start), (far - start) / (end - start)))
        low, high = max(low, first), min(high, last)
    return low <= high


def border(box: Box, x: float, y: float) -> float:
    if outside := distance(box, x, y):
        return outside
    return min(x - box[0], box[0] + box[2] - x, y - box[1], box[1] + box[3] - y)


def edge(box: Box, shape: str, toward: tuple[float, float], gap: float = 6) -> tuple[float, float]:
    """Where a line from the centre of `box` toward a point leaves the shape."""
    cx, cy = center(box)
    dx, dy = toward[0] - cx, toward[1] - cy
    if not (dx or dy):
        return cx, cy
    half_w, half_h = box[2] / 2 + gap, box[3] / 2 + gap
    a, b = abs(dx) / half_w, abs(dy) / half_h
    scale = 1 / {"ellipse": math.hypot(a, b), "diamond": a + b}.get(shape, max(a, b))
    return cx + dx * scale, cy + dy * scale


def points_of(element: dict) -> list[tuple[float, float]]:
    return [(element["x"] + p[0], element["y"] + p[1]) for p in element.get("points") or []]


def box_of(element: dict) -> Box:
    if element["type"] in (*LINES, "freedraw") and (points := points_of(element)):
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        return min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
    return element["x"], element["y"], element.get("width") or 0, element.get("height") or 0


# Automatic layout -------------------------------------------------------------


def levels(ids: list[str], links: list[tuple[str, str]], given: dict[str, int]) -> dict[str, int]:
    """Rows from top to bottom. A link leads down, but the shortest way counts, so two
    firewalls below the internet stay side by side although they are linked."""
    level = dict(given)
    down: dict[str, list[str]] = {i: [] for i in ids}
    up: dict[str, list[str]] = {i: [] for i in ids}
    for a, b in links:
        down[a].append(b)
        up[b].append(a)

    def spread(queue: list[str], both: bool) -> None:
        for i in queue:  # grows while it is read
            steps = [(j, 1) for j in down[i]] + ([(j, -1) for j in up[i]] if both else [])
            for j, step in steps:
                if j not in level:
                    level[j] = level[i] + step
                    queue.append(j)

    spread([i for i in ids if i in level], False)
    for start in sorted(ids, key=lambda i: bool(up[i])):  # tops first, in the given order
        # What hangs on known devices from the side or from above joins them.
        spread([i for i in ids if i in level], True)
        if start not in level and (down[start] or up[start]):
            level[start] = 0
            spread([start], False)
    alone = [i for i in ids if i not in level]
    if alone:
        # Devices without links: rows of their own at the bottom.
        per_row = min(ROW, max(3, math.ceil(math.sqrt(len(alone) * 1.6))))
        first = max(level.values(), default=-1) + 1
        level |= {i: first + n // per_row for n, i in enumerate(alone)}
    return level


def layered(
    sizes: dict[str, tuple[float, float]],
    links: list[tuple[str, str]],
    given: dict[str, int],
    named: dict[frozenset[str], float],
) -> dict[str, tuple[float, float]]:
    """Top left corners of a drawing on an empty sheet. `named`: width of the text on a link,
    which needs room between two devices side by side."""
    ids = list(sizes)
    level = levels(ids, links, given)
    rows: list[list[str]] = []
    for number in sorted(set(level.values())):
        row = [i for i in ids if level[i] == number]
        rows += [row[n : n + ROW] for n in range(0, len(row), ROW)]
    near: dict[str, list[str]] = {i: [] for i in ids}
    for a, b in links:
        near[a].append(b)
        near[b].append(a)

    x: dict[str, float] = {}  # centres

    def place(row: list[str], wanted: list[float]) -> None:
        """As close as possible to the wanted centres, in this order and without overlap."""
        at: list[float] = []
        for n, i in enumerate(row):
            least = -math.inf
            if n:
                gap = max(GAP_X, named.get(frozenset((row[n - 1], i)), 0) + 70)
                least = at[-1] + (sizes[row[n - 1]][0] + sizes[i][0]) / 2 + gap
            at.append(max(wanted[n], least))
        shift = sum(w - a for w, a in zip(wanted, at, strict=True)) / len(row)
        x.update({i: a + shift for i, a in zip(row, at, strict=True)})

    for row in rows:
        place(row, [0.0] * len(row))
    for sweep in range(30):
        for row in rows if sweep % 2 == 0 else reversed(rows):
            middle = {
                i: sum(x[j] for j in near[i]) / len(near[i]) if near[i] else x[i] for i in row
            }
            if sweep < 6:  # then the order is settled
                row.sort(key=lambda i: middle[i])
            place(row, [middle[i] for i in row])

    out, y = {}, 0.0
    for row in rows:
        height = max(sizes[i][1] for i in row)
        for i in row:
            out[i] = (round(x[i] - sizes[i][0] / 2), round(y + (height - sizes[i][1]) / 2))
        y += height + GAP_Y
    return out


# Drawing ----------------------------------------------------------------------


def _element(kind: str, element_id: str, box: Box, **more) -> dict:
    return {
        "id": element_id,
        "type": kind,
        "x": box[0],
        "y": box[1],
        "width": box[2],
        "height": box[3],
        "angle": 0,
        "strokeColor": "#1e1e1e",
        "backgroundColor": "transparent",
        "fillStyle": "solid",
        "strokeWidth": 2,
        "strokeStyle": "solid",
        "roughness": 1,
        "opacity": 100,
        "groupIds": [],
        "frameId": None,
        "roundness": None,
        "seed": secrets.randbelow(2**31),
        "version": 1,
        "versionNonce": secrets.randbelow(2**31),
        "isDeleted": False,
        "boundElements": [],
        "updated": int(time.time() * 1000),
        "link": None,
        "locked": False,
    } | more


def _touch(element: dict) -> None:
    element["version"] = element.get("version", 1) + 1
    element["versionNonce"] = secrets.randbelow(2**31)
    element["updated"] = int(time.time() * 1000)


class Drawing:
    """The elements of one sketch. IDs of devices and links are Excalidraw IDs; an icon
    from the library is a group and goes by the ID of its group."""

    def __init__(self, elements: list[dict], style: Style | None = None) -> None:
        self.style = style or {}
        self.size = self.style.get("fontSize", SIZE)
        self.link_size = self.style.get("fontSize", SMALL)
        self.stroke = {
            key: value
            for key, value in self.style.items()
            if key
            in ("strokeColor", "strokeWidth", "strokeStyle", "roughness", "opacity", "fillStyle")
        }
        self.elements = elements
        self.by_id = {e["id"]: e for e in elements}
        self._read()

    # Reading

    def _read(self) -> None:
        every: dict[str, list[dict]] = {}
        for e in self.elements:
            for group in e.get("groupIds") or []:
                every.setdefault(group, []).append(e)
        # Several texts: devices somebody grouped to move them together, not an icon.
        icons = {
            group
            for group, members in every.items()
            if len(members) > 1 and sum(e["type"] == "text" for e in members) <= 1
        }
        groups: dict[str, list[dict]] = {}
        for e in self.elements:
            if own := [group for group in e.get("groupIds") or [] if group in icons]:
                groups.setdefault(own[-1], []).append(e)  # the outermost one
        self.devices: dict[str, list[dict]] = {}  # ID -> its elements without the label
        self.labels: dict[str, dict] = {}  # ID of a device or link -> its text element
        self.lines: list[dict] = []
        self.free: list[dict] = []  # texts on their own
        self.other: list[dict] = []
        owner: dict[str, str] = {}  # element ID -> device ID
        for key, members in groups.items():
            self.devices[key] = [e for e in members if e["type"] != "text"] or members
            owner |= {e["id"]: key for e in members}
            texts = [e for e in members if e["type"] == "text"]
            if len(texts) == 1 and len(members) > 1:
                self.labels[key] = texts[0]
        texts = []
        for e in self.elements:
            if e["id"] in owner:
                continue
            if e["type"] in SHAPES or e["type"] in ("frame", "image"):
                self.devices[e["id"]] = [e]
                owner[e["id"]] = e["id"]
            elif e["type"] in LINES:
                self.lines.append(e)
            elif e["type"] == "text":
                texts.append(e)
            else:
                self.other.append(e)
        self.owner = owner
        links = {e["id"] for e in self.lines}
        self.boxes = boxes = {key: self.box(key) for key in self.devices}
        self.zones = {
            key
            for key, box in boxes.items()
            if any(k != key and b != box and contains(box, b) for k, b in boxes.items())
        }
        for e in texts:
            holder = e.get("containerId")
            holder = owner.get(holder, holder)
            if holder in links or holder in self.devices:
                self.labels[holder] = e
        for e in texts:
            if e in self.labels.values():
                continue
            holder = self._holder(e, boxes)
            if holder:
                self.labels[holder] = e
            else:
                self.free.append(e)

    def _holder(self, text: dict, boxes: dict[str, Box]) -> str | None:
        """The device a loose text belongs to: it lies inside, or right below an icon."""
        x, y = center(box_of(text))
        inside = [
            key
            for key, b in boxes.items()
            if key not in self.labels and b[0] <= x <= b[0] + b[2] and b[1] <= y <= b[1] + b[3]
        ]
        if inside:
            return min(inside, key=lambda key: boxes[key][2] * boxes[key][3])
        for key, b in boxes.items():
            below = text["y"] - (b[1] + b[3])
            icon = len(self.devices[key]) > 1 or self.devices[key][0]["type"] == "image"
            if icon and key not in self.labels and b[0] <= x <= b[0] + b[2] and -10 <= below <= 40:
                return key
        return None

    def box(self, device: str) -> Box:
        return union([box_of(e) for e in self.devices[device]])

    def kind(self, device: str) -> str:
        members = self.devices[device]
        return "icon" if len(members) > 1 or device not in self.by_id else members[0]["type"]

    def _end(self, line: dict, which: str) -> str | None:
        """The device at one end: bound by Excalidraw, or drawn up to it by hand."""
        bound = line.get(f"{which}Binding")
        if bound and (key := self.owner.get(bound["elementId"])):
            return key
        points = points_of(line)
        if not points:
            return None
        x, y = points[0 if which == "start" else -1]
        near = []
        for key, box in self.boxes.items():
            # Inside a zone with devices only a line up to its border means the zone.
            gap = border(box, x, y) if key in self.zones else distance(box, x, y)
            if gap <= 30:
                near.append((gap, box[2] * box[3], key))
        return min(near)[2] if near else None

    def text(self, key: str) -> str:
        if key in self.labels:
            label = self.labels[key]
            return " ".join((label.get("originalText") or label.get("text") or "").split())
        members = self.devices.get(key, [])
        return (members[0].get("name") or "") if members else ""

    def ends(self, line: dict) -> tuple[str | None, str | None]:
        a, b = self._end(line, "start"), self._end(line, "end")
        # A line within one device is part of its picture.
        return (None, None) if a == b else (a, b)

    def describe(self) -> dict:
        names = {value: key for key, value in COLORS.items()}
        boxes = self.boxes
        devices = []
        for key, box in boxes.items():
            first = self.devices[key][0]
            entry = {
                "id": key,
                "text": self.text(key),
                "shape": self.kind(key),
                **dict(zip(("x", "y", "width", "height"), map(round, box), strict=True)),
            }
            if (color := first.get("backgroundColor")) in names and color != COLORS["none"]:
                entry["color"] = names[color]
            around = [k for k, b in boxes.items() if k != key and contains(b, box) and b != box]
            if around:
                entry["inside"] = min(around, key=lambda k: boxes[k][2] * boxes[k][3])
            devices.append(entry)
        links, loose = [], 0
        for line in self.lines:
            a, b = self.ends(line)
            if a is None and b is None and line["id"] not in self.labels:
                loose += 1
                continue
            start, end = line.get("startArrowhead"), line.get("endArrowhead")
            links.append(
                {
                    "id": line["id"],
                    "from": a,
                    "to": b,
                    "text": self.text(line["id"]),
                    "arrow": "both" if start and end else "to" if end else "from" if start else "",
                    "style": line.get("strokeStyle", "solid"),
                }
            )
        other = Counter(e["type"] for e in self.other)
        if loose:
            other["line"] = loose
        return {
            "devices": devices,
            "links": links,
            "texts": [
                {"id": e["id"], "text": e.get("originalText") or e.get("text") or ""}
                | {"x": round(e["x"]), "y": round(e["y"])}
                for e in self.free
            ],
            "other": dict(other),
        }

    # Adding

    def _new_id(self, wanted: str = "") -> str:
        if not wanted:
            return secrets.token_urlsafe(12)
        if wanted in self.by_id or wanted in self.devices:
            raise DrawingError(f"The ID '{wanted}' is already in use in this sketch.")
        return wanted

    def _add(self, element: dict, first: bool = False) -> None:
        # Links go below everything else, so they pass behind a device in their way.
        self.elements.insert(0 if first else len(self.elements), element)
        self.by_id[element["id"]] = element

    def _label(self, holder: dict, text: str, size: float, at: tuple[float, float]) -> None:
        shown = wrap(text, size)
        width, height = text_size(shown, size)
        self._add(
            _element(
                "text",
                label := self._new_id(),
                (at[0] - width / 2, at[1] - height / 2, width, height),
                fontSize=size,
                fontFamily=self.style.get("fontFamily", FONT),
                **self.stroke,
                text=shown,
                originalText=text,
                textAlign="center",
                verticalAlign="middle",
                containerId=holder["id"],
                autoResize=True,
                lineHeight=LINE,
            )
        )
        holder["boundElements"] = [*(holder.get("boundElements") or []), _bound(label, "text")]

    def add(self, devices: list[dict], links: list[dict], texts: list[dict]) -> None:
        """Devices: id, text, shape, color, level, x, y. Links: from, to, text, arrow, style.
        Texts: text, x, y. Whatever has no position gets one."""
        sizes = {}
        for d in devices:
            self._new_id(d["id"])
            if d["id"] in sizes:
                raise DrawingError(f"The device ID '{d['id']}' occurs twice.")
            if (d.get("x") is None) != (d.get("y") is None):
                raise DrawingError(f"Device '{d['id']}': give both x and y or neither.")
            sizes[d["id"]] = box_size(d["text"], d["shape"], self.size)
        for link in links:
            for end in (link["from"], link["to"]):
                if end not in sizes and end not in self.devices:
                    raise DrawingError(f"There is no device '{end}'.")
            if link["from"] == link["to"]:
                raise DrawingError(f"Device '{link['from']}' cannot be linked to itself.")
        named: dict[frozenset[str], float] = {}
        for link in links:
            pair = frozenset((link["from"], link["to"]))
            width = (
                text_size(wrap(link["text"], self.link_size), self.link_size)[0]
                if link["text"]
                else 0
            )
            named[pair] = max(width, named.get(pair, 0))
        at = self._positions(devices, sizes, [(link["from"], link["to"]) for link in links], named)
        for d in devices:
            box = (*at[d["id"]], *sizes[d["id"]])
            rounded = {"type": 3} if d["shape"] == "rectangle" else {"type": 2}
            element = _element(
                d["shape"],
                d["id"],
                box,
                **self.stroke,
                backgroundColor=COLORS[d["color"]]
                if d.get("color")
                else self.style.get("backgroundColor", COLORS["none"]),
                roundness=None
                if d["shape"] == "ellipse" or self.style.get("roundness") == "sharp"
                else rounded,
            )
            self._add(element)
            if d["text"].strip():
                self._label(element, d["text"].strip(), self.size, center(box))
        self._read()
        for link in links:
            self._link(link)
        self._read()
        for t in texts:
            self._text(t)
        self._read()

    def _positions(
        self,
        devices: list[dict],
        sizes: dict[str, tuple[float, float]],
        links: list[tuple[str, str]],
        named: dict[frozenset[str], float],
    ) -> dict[str, tuple[float, float]]:
        at = {d["id"]: (d["x"], d["y"]) for d in devices if d.get("x") is not None}
        level = {d["id"]: d["level"] for d in devices if d.get("level") is not None}
        inner = [link for link in links if link[0] in sizes and link[1] in sizes]
        if not self.elements and not at:
            return layered(sizes, inner, level, named)

        placed = {key: self.box(key) for key in self.devices}
        placed |= {i: (*at[i], *sizes[i]) for i in at}
        # What a new link should not cross.
        solid = [
            *(box for key, box in placed.items() if key not in self.zones),
            *(box_of(e) for e in self.free),
        ]
        taken = [
            *placed.values(),
            *(box_of(e) for e in [*self.labels.values(), *self.free, *self.other]),
        ]
        for line in self.lines:  # a line takes the room it covers, not its bounding box
            for (x1, y1), (x2, y2) in zip(p := points_of(line), p[1:], strict=False):
                steps = max(1, int(math.hypot(x2 - x1, y2 - y1) / 20))
                taken += [
                    (x1 + (x2 - x1) * n / steps, y1 + (y2 - y1) * n / steps, 0, 0)
                    for n in range(steps + 1)
                ]

        # Next to what they are linked to, one after the other.
        waiting = [i for i in sizes if i not in at]
        while True:
            anchors: dict[str, list[tuple[str, bool]]] = {}
            for a, b in links:
                if b in waiting and a in placed:
                    anchors.setdefault(b, []).append((a, True))
                if a in waiting and b in placed:
                    anchors.setdefault(a, []).append((b, False))
            if not anchors:
                break
            for i in [i for i in waiting if i in anchors]:
                box = self._spot(
                    sizes[i], [(placed[k], below) for k, below in anchors[i]], taken, solid
                )
                at[i], placed[i] = box[:2], box
                taken.append(box)
                solid.append(box)
                waiting.remove(i)
        if waiting:
            # Not linked to anything here: a block of its own on the right.
            block = layered(
                {i: sizes[i] for i in waiting},
                [link for link in inner if link[0] in waiting and link[1] in waiting],
                level,
                named,
            )
            area = union(taken) if taken else (-2 * GAP_X, 0, 0, 0)
            left = min(x for x, _ in block.values())
            for i, (x, y) in block.items():
                at[i] = (round(area[0] + area[2] + 2 * GAP_X + x - left), round(area[1] + y))
        return at

    def _spot(
        self,
        size: tuple[float, float],
        anchors: list[tuple[Box, bool]],
        taken: list[Box],
        solid: list[Box],
    ) -> Box:
        """The free place closest to the middle below (or above) the linked devices, rather
        beside others in that row than further away."""
        below = sum(1 if b else -1 for _, b in anchors) >= 0
        x = sum(center(box)[0] for box, _ in anchors) / len(anchors) - size[0] / 2
        if below:
            y = max(box[1] + box[3] for box, _ in anchors) + GAP_Y
        else:
            y = min(box[1] for box, _ in anchors) - GAP_Y - size[1]
        fallback: Box | None = None
        steps = [(dx, dy) for dx in range(-3000, 3001, 50) for dy in range(0, 3001, 50)]
        for dx, dy in sorted(steps, key=lambda s: (abs(s[0]) + 4 * s[1], s)):
            box = (round(x + dx), round(y + (dy if below else -dy)), *size)
            if any(overlaps(box, other, CLEAR) for other in taken):
                continue
            fallback = fallback or box
            others = [b for b in solid if b not in [a for a, _ in anchors]]
            if not any(crosses(center(a), center(box), b) for a, _ in anchors for b in others):
                return box
        if fallback:
            return fallback
        area = union(taken)
        return (round(area[0] + area[2] + 2 * GAP_X), round(area[1]), *size)

    def _link(self, link: dict) -> None:
        # A binding needs a shape; an icon is a group of lines, so its links stay unbound.
        ends = [self._anchor(link["from"]), self._anchor(link["to"])]
        stroke = self.stroke.copy()
        if link.get("style"):
            stroke["strokeStyle"] = link["style"]
        start, end = self.style.get("startArrowhead"), self.style.get("endArrowhead")
        if link.get("arrow") is not None:
            start = "arrow" if link["arrow"] in ("from", "both") else None
            end = "arrow" if link["arrow"] in ("to", "both") else None
        element = _element(
            "arrow",
            self._new_id(),
            (0, 0, 0, 0),
            roundness=None if self.style.get("roundness") == "sharp" else {"type": 2},
            **stroke,
            points=[],
            lastCommittedPoint=None,
            startBinding=ends[0] and {"elementId": ends[0]["id"], "focus": 0, "gap": 6},
            endBinding=ends[1] and {"elementId": ends[1]["id"], "focus": 0, "gap": 6},
            startArrowhead=start,
            endArrowhead=end,
            elbowed=False,
        )
        a, b = link["from"], link["to"]
        self._route(element, a, b, _aside(len(self._between(a, b)), a, b))
        self._add(element, first=True)
        self.lines.insert(0, element)
        for end in ends:
            if end:
                bound = _bound(element["id"], "arrow")
                end["boundElements"] = [*(end.get("boundElements") or []), bound]
                _touch(end)
        if link["text"].strip():
            self._label(element, link["text"].strip(), self.link_size, _middle(element))

    def _anchor(self, device: str) -> dict | None:
        element = self.by_id.get(device)
        return element if element and element["type"] in (*SHAPES, "image", "text") else None

    def _route(self, line: dict, a: str, b: str, side: float = 0) -> None:
        box_a, box_b = self.box(a), self.box(b)
        start = edge(box_a, self.kind(a), center(box_b))
        end = edge(box_b, self.kind(b), center(box_a))
        if side and (length := math.dist(start, end)):
            dx, dy = (end[0] - start[0]) / length * side, (end[1] - start[1]) / length * side
            start, end = (start[0] - dy, start[1] + dx), (end[0] - dy, end[1] + dx)
        line["x"], line["y"] = start
        line["points"] = [[0, 0], [end[0] - start[0], end[1] - start[1]]]
        line["width"], line["height"] = abs(end[0] - start[0]), abs(end[1] - start[1])

    def _text(self, t: dict) -> None:
        shown = wrap(t["text"].strip(), self.size, 600)
        width, height = text_size(shown, self.size)
        x, y = t.get("x"), t.get("y")
        if (x is None) != (y is None):
            raise DrawingError("A text needs both x and y or neither.")
        if x is None:
            area = union([box_of(e) for e in self.elements]) if self.elements else (0, 0, 0, 0)
            x, y = area[0], area[1] + area[3] + (CLEAR if self.elements else 0)
        self._add(
            _element(
                "text",
                self._new_id(),
                (x, y, width, height),
                fontSize=self.size,
                fontFamily=self.style.get("fontFamily", FONT),
                **self.stroke,
                text=shown,
                originalText=shown,
                textAlign="left",
                verticalAlign="top",
                containerId=None,
                autoResize=True,
                lineHeight=LINE,
            )
        )
        self.free.append(self.elements[-1])

    # Changing

    def update(self, key: str, change: dict) -> None:
        """New text, color or position of one device, link or text."""
        line = next((e for e in self.lines if e["id"] == key), None)
        text = next((e for e in self.free if e["id"] == key), None)
        if key not in self.devices and line is None and text is None:
            raise DrawingError(f"There is no element '{key}'.")
        moves = change.get("x") is not None or change.get("y") is not None
        if line is not None and (moves or change.get("color")):
            raise DrawingError(f"'{key}' is a link: it follows its devices, only text can change.")
        if text is not None:
            if change.get("color"):
                raise DrawingError(f"'{key}' is a text and has no color.")
            if change.get("text") is not None:
                self._rewrite(text, change["text"], 600)
            self._shift([text], text, change)
            return
        if change.get("text") is not None:
            self._relabel(key, line, change["text"].strip())
        if key in self.devices:
            if color := change.get("color"):
                for e in self.devices[key]:
                    if e["type"] in SHAPES:
                        e["backgroundColor"], e["fillStyle"] = COLORS[color], "solid"
                        _touch(e)
            if moves:
                x, y, *_ = self.box(key)
                members = [*self.devices[key], *([self.labels[key]] if key in self.labels else [])]
                self._shift(members, {"x": x, "y": y}, change)
            self._follow(key)
        self._read()

    def _shift(self, members: list[dict], origin: dict, change: dict) -> None:
        dx = change["x"] - origin["x"] if change.get("x") is not None else 0
        dy = change["y"] - origin["y"] if change.get("y") is not None else 0
        for e in members:
            if dx or dy:
                e["x"], e["y"] = e["x"] + dx, e["y"] + dy
                _touch(e)

    def _rewrite(self, label: dict, text: str, limit: float = 240) -> None:
        size = label.get("fontSize", SIZE)
        x, y = center(box_of(label))
        label["text"], label["originalText"] = wrap(text, size, limit), text
        label["width"], label["height"] = text_size(label["text"], size)
        if label.get("textAlign") == "center" or label.get("containerId"):
            label["x"], label["y"] = x - label["width"] / 2, y - label["height"] / 2
        _touch(label)

    def _relabel(self, key: str, line: dict | None, text: str) -> None:
        label = self.labels.get(key)
        if not text:
            if label:
                self._drop({label["id"]})
            return
        element = line or self.by_id.get(key)
        if label is None:
            if element is None or element["type"] not in (*SHAPES, *LINES):
                raise DrawingError(f"'{key}' cannot have a text. Add one with add_texts.")
            middle = _middle(line) if line else center(self.box(key))
            self._label(element, text, self.link_size if line else self.size, middle)
            _touch(element)
        else:
            self._rewrite(label, text)
        if line is None and element is not None and element["type"] in SHAPES:
            # The device keeps its corner and only grows if the text needs it.
            width, height = box_size(
                text, element["type"], label.get("fontSize", SIZE) if label else self.size
            )
            if width > element["width"] or height > element["height"]:
                element["width"] = max(width, element["width"])
                element["height"] = max(height, element["height"])
                _touch(element)
            label = self.labels.get(key) or self.elements[-1]
            x, y = center(box_of(element))
            if label.get("containerId") == key:
                label["x"], label["y"] = x - label["width"] / 2, y - label["height"] / 2

    def _follow(self, device: str) -> None:
        """The links of a device keep touching it, also those drawn by hand."""
        # `boxes` still has the place it was at, so unbound ends are found there.
        for line in self.lines:
            bound = [which for which in ("start", "end") if self._end(line, which) == device]
            if not bound:
                continue
            a, b = self.ends(line)
            points = points_of(line)
            if len(points) == 2 and a and b and a != b:
                before = _middle(line)
                number = [e["id"] for e in self._between(a, b)].index(line["id"])
                self._route(line, a, b, _aside(number, a, b))
            else:
                before = _middle(line)
                at = 0 if bound[0] == "start" else -1
                other = points[1 if at == 0 else -2]
                points[at] = edge(self.box(device), self.kind(device), other)
                line["x"], line["y"] = points[0]
                line["points"] = [[x - points[0][0], y - points[0][1]] for x, y in points]
                _, _, line["width"], line["height"] = box_of(line)
            _touch(line)
            if label := self.labels.get(line["id"]):
                after = _middle(line)
                label["x"] += after[0] - before[0]
                label["y"] += after[1] - before[1]
                _touch(label)

    def _between(self, a: str, b: str) -> list[dict]:
        """The links between two devices, oldest first (new ones go to the front)."""
        return [e for e in reversed(self.lines) if set(self.ends(e)) == {a, b}]

    def remove(self, keys: list[str]) -> None:
        """Take out devices, links and texts; links of a removed device go with it."""
        gone: set[str] = set()
        for key in keys:
            if key in self.devices:
                gone |= {e["id"] for e in self.elements if self.owner.get(e["id"]) == key}
                for line in self.lines:
                    if key in self.ends(line):
                        gone.add(line["id"])
                        if label := self.labels.get(line["id"]):
                            gone.add(label["id"])
            elif key not in {e["id"] for e in [*self.lines, *self.free]}:
                raise DrawingError(f"There is no element '{key}'.")
            gone.add(key)
            if label := self.labels.get(key):
                gone.add(label["id"])
        self._drop(gone)
        if not self.elements:
            raise DrawingError("This would empty the sketch. Ask the user to do that in netdeck.")

    def _drop(self, gone: set[str]) -> None:
        self.elements[:] = [e for e in self.elements if e["id"] not in gone]
        for e in self.elements:
            bound = e.get("boundElements") or []
            if any(b["id"] in gone for b in bound):
                e["boundElements"] = [b for b in bound if b["id"] not in gone]
                _touch(e)
        self.by_id = {e["id"]: e for e in self.elements}
        self._read()


def _aside(number: int, a: str, b: str) -> float:
    """Several links between two devices run side by side, whatever their direction."""
    side = math.ceil(number / 2) * (26 if number % 2 else -26)
    return side if a < b else -side


def _bound(element_id: str, kind: str) -> dict:
    return {"id": element_id, "type": kind}


def _middle(line: dict) -> tuple[float, float]:
    points = points_of(line)
    if len(points) % 2:
        return points[len(points) // 2]
    (x1, y1), (x2, y2) = points[len(points) // 2 - 1], points[len(points) // 2]
    return (x1 + x2) / 2, (y1 + y2) / 2
