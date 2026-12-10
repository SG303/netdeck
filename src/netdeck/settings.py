"""Key/value settings stored in the core `settings` table (JSON values)."""

from __future__ import annotations

import json
from typing import Any

from netdeck.db import Database

DEFAULTS: dict[str, Any] = {
    "backup.second_location": "",
    "backup.last_daily": "",
}


class Settings:
    def __init__(self, db: Database) -> None:
        self.db = db

    def get(self, key: str) -> Any:
        row = self.db.query_one("SELECT value FROM settings WHERE key = ?", (key,))
        if row is None:
            return DEFAULTS.get(key)
        return json.loads(row["value"])

    def set(self, key: str, value: Any) -> None:
        with self.db.write() as conn:
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                (key, json.dumps(value)),
            )
