"""Codes for the German messages of the API.

`messages.json` lists every message with its code and its English text. The frontend reads
the same file to show messages in the chosen language. `{name}` stands for a value; `nested`
names a value that is itself such a message.
"""

from __future__ import annotations

import functools
import json
import re
from importlib import resources


@functools.cache
def catalog() -> list[dict]:
    return json.loads(resources.files("netdeck").joinpath("messages.json").read_text("utf-8"))


@functools.cache
def _patterns() -> list[tuple[re.Pattern[str], str]]:
    # The longest fixed text first: "Ungültig: Port {port}" before "Ungültig: {reason}".
    entries = sorted(catalog(), key=lambda e: -len(re.sub(r"\{\w+\}", "", e["de"])))
    return [(re.compile(_expression(e["de"]), re.S), e["code"]) for e in entries]


def _expression(template: str) -> str:
    parts = re.split(r"\{\w+\}", template)
    return "(.*)".join(re.escape(part) for part in parts)


def code(message: str) -> str | None:
    """The code of a message, or None if it is not in the catalog."""
    return next((c for pattern, c in _patterns() if pattern.fullmatch(message)), None)
