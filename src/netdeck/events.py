"""The single Server-Sent Events channel (`/api/events`).

Every browser tab opens exactly one stream; modules publish to topics and the
client filters them. A client that falls behind is dropped; on reconnect it
reloads a snapshot from the API.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

KEEPALIVE_S = 15
QUEUE_SIZE = 1000
_CLOSE = object()


class EventBroker:
    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue] = set()

    def publish(self, topic: str, data: Any = None) -> None:
        message = json.dumps({"topic": topic, "data": data}, separators=(",", ":"))
        for queue in list(self._subscribers):
            try:
                queue.put_nowait(message)
            except asyncio.QueueFull:
                self._subscribers.discard(queue)
                _drop(queue)

    def close(self) -> None:
        for queue in list(self._subscribers):
            _drop(queue)
        self._subscribers.clear()

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)

    async def stream(self) -> AsyncIterator[str]:
        queue: asyncio.Queue = asyncio.Queue(QUEUE_SIZE)
        self._subscribers.add(queue)
        try:
            yield "retry: 2000\n\n"
            yield _format("hello", None)
            while True:
                try:
                    item = await asyncio.wait_for(queue.get(), KEEPALIVE_S)
                except TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                if item is _CLOSE:
                    return
                yield f"data: {item}\n\n"
        finally:
            self._subscribers.discard(queue)


def _drop(queue: asyncio.Queue) -> None:
    """Empty the queue and leave only the close marker in it."""
    while not queue.empty():
        queue.get_nowait()
    queue.put_nowait(_CLOSE)


def _format(topic: str, data: Any) -> str:
    return "data: " + json.dumps({"topic": topic, "data": data}, separators=(",", ":")) + "\n\n"
