"""PNG images for MCP, including a plain rendering of the agent's drawing primitives."""

from __future__ import annotations

import io
import math

from .drawing import LINES, SHAPES, box_of, points_of, union

SIZE = 1280
PADDING = 24


def preview_png(raw: bytes | None) -> bytes | None:
    if raw is None:
        return None
    from PIL import Image

    try:
        with Image.open(io.BytesIO(raw), formats=["PNG", "WEBP"]) as image:
            # Browser previews fit within SIZE. Bound decoding for stored custom previews.
            if image.width * image.height > 4 * SIZE**2:
                return None
            image.thumbnail((SIZE, SIZE))
            out = io.BytesIO()
            image.convert("RGBA" if image.has_transparency_data else "RGB").save(out, "PNG")
            return out.getvalue()
    except OSError, SyntaxError, ValueError, Image.DecompressionBombError:
        return None


def topology_png(scene: dict) -> bytes | None:
    from PIL import Image, ImageDraw, ImageFont

    try:
        elements = [e for e in scene["elements"] if not e.get("isDeleted")]
        if not elements or any(
            e.get("type") not in (*SHAPES, *LINES, "text")
            or e.get("angle", 0) != 0
            or e.get("opacity", 100) != 100
            or (e["type"] in SHAPES and e.get("fillStyle", "solid") != "solid")
            or (e["type"] in LINES and len(e.get("points") or []) != 2)
            or e.get("elbowed")
            for e in elements
        ):
            return None

        left, top, width, height = union([box_of(e) for e in elements])
        if not all(map(math.isfinite, (left, top, width, height))):
            return None
        scale = min(1, (SIZE - 2 * PADDING) / max(width, height, 1))

        def point(x, y):
            return (x - left) * scale + PADDING, (y - top) * scale + PADDING

        background = scene["appState"].get("viewBackgroundColor", "white")
        size = math.ceil(width * scale) + 2 * PADDING, math.ceil(height * scale) + 2 * PADDING
        image = Image.new("RGB", size, background)
        draw = ImageDraw.Draw(image)
        links = {e["id"] for e in elements if e["type"] in LINES}
        for element in elements:
            kind = element["type"]
            x, y, w, h = box_of(element)
            x0, y0 = point(x, y)
            x1, y1 = point(x + w, y + h)
            stroke = element.get("strokeColor", "#1e1e1e")
            line_width = max(1, round(element.get("strokeWidth", 2) * scale))
            if line_width > SIZE:
                return None
            if kind in LINES:
                start, end = (point(*p) for p in points_of(element))
                _link(draw, start, end, element, stroke, line_width)
            elif kind == "text":
                font_size = max(1, round(element.get("fontSize", 20) * scale))
                if font_size > SIZE:
                    return None
                font = ImageFont.load_default(size=font_size)
                centered = element.get("textAlign") == "center"
                anchor = "mt" if centered else "lt"
                step = font.size * element.get("lineHeight", 1.25)
                tx = (x0 + x1) / 2 if centered else x0
                for i, line in enumerate(element.get("text", "").split("\n")):
                    at = tx, y0 + i * step
                    if line and element.get("containerId") in links:
                        draw.rectangle(
                            draw.textbbox(at, line, font=font, anchor=anchor), background
                        )
                    draw.text(at, line, stroke, font=font, anchor=anchor)
            else:
                fill = element.get("backgroundColor")
                style = {
                    "fill": None if fill == "transparent" else fill,
                    "outline": stroke,
                    "width": line_width,
                }
                if kind == "diamond":
                    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
                    draw.polygon([(mx, y0), (x1, my), (mx, y1), (x0, my)], **style)
                elif kind == "ellipse":
                    draw.ellipse((x0, y0, x1, y1), **style)
                else:
                    draw.rectangle((x0, y0, x1, y1), **style)
        out = io.BytesIO()
        image.save(out, "PNG")
        return out.getvalue()
    except KeyError, IndexError, OSError, OverflowError, TypeError, ValueError:
        # Free-form scenes can also come from .excalidraw imports.
        return None


def _link(draw, start, end, element, color, width):
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dy)
    if not length:
        return
    if element.get("strokeStyle") in {"dashed", "dotted"}:
        dash = 4 * width if element["strokeStyle"] == "dashed" else width

        def along(distance):
            return start[0] + dx * distance / length, start[1] + dy * distance / length

        for offset in range(0, math.ceil(length), dash + 3 * width):
            draw.line((along(offset), along(min(offset + dash, length))), color, width=width)
    else:
        draw.line((start, end), color, width=width)

    angle = math.atan2(dy, dx)
    for field, tip, direction in (
        ("endArrowhead", end, angle),
        ("startArrowhead", start, angle + math.pi),
    ):
        if element.get(field):
            for side in (-0.45, 0.45):
                wing = (
                    tip[0] - 6 * width * math.cos(direction + side),
                    tip[1] - 6 * width * math.sin(direction + side),
                )
                draw.line((tip, wing), color, width=width)
