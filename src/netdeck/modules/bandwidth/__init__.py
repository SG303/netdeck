"""Bandwidth calculator: a static app embedded unchanged from a pinned commit.

`scripts/fetch_calculator.py` copies it into the UI build; it is served
under /apps/bandwidth/ and shown in a same-origin iframe.
"""

from netdeck.registry import Module

MODULE = Module(
    id="bandwidth",
    name="Bandbreitenrechner",
    description="Bedarf für Access-Ports, Uplinks und WLAN aus einem Client-Mix.",
    icon="gauge",
    kind="embedded",
)
