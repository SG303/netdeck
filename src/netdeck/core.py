"""Shared services handed to every module."""

from __future__ import annotations

from dataclasses import dataclass

from netdeck.config import Config
from netdeck.db import Database
from netdeck.events import EventBroker
from netdeck.settings import Settings


@dataclass
class Core:
    cfg: Config
    db: Database
    settings: Settings
    broker: EventBroker
