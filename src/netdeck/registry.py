"""Module contract and the explicit list of modules."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, Protocol

from fastapi import APIRouter

from netdeck.core import Core
from netdeck.db import MigrationSet

if TYPE_CHECKING:
    from netdeck.agent import Tools


class Service(Protocol):
    async def start(self) -> None: ...
    async def stop(self) -> None: ...


@dataclass(frozen=True)
class Module:
    """Manifest of one module.

    Native modules have routes under /api/m/<id>/ and a frontend route folder
    under /m/<id>/; embedded modules are static apps served under /apps/<id>/.
    """

    id: str
    name: str
    description: str
    icon: str
    kind: Literal["native", "embedded"]
    router: APIRouter | None = None
    migrations: MigrationSet | None = None
    service: Callable[[Core], Service] | None = None
    # Registers the tools for AI agents (see agent.py).
    tools: Callable[[Tools], None] | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "icon": self.icon,
            "kind": self.kind,
            "path": f"/m/{self.id}" if self.kind == "native" else f"/embed/{self.id}",
        }


def modules() -> list[Module]:
    from netdeck.modules import bandwidth, desk, mac, ping, sketch, survey

    return [
        desk.MODULE,
        ping.MODULE,
        bandwidth.MODULE,
        mac.MODULE,
        survey.MODULE,
        sketch.MODULE,
    ]
