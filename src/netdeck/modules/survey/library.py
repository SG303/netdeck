"""The source checkout and the installed wheel share one catalog."""

import hashlib
import json
from functools import lru_cache
from pathlib import Path

from .validate import check


class Library:
    def __init__(self, data):
        check(data)
        self.data = data
        self.questions = {q["id"]: q for q in data["questions"]}
        self.templates = {t["id"]: t for t in data["templates"]}
        self.topics = {t["id"]: t for t in data["topics"]}
        self.content = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        self.digest = hashlib.sha256(self.content.encode()).hexdigest()


@lru_cache(maxsize=1)
def bundled() -> Library:
    path = Path(__file__).with_name("library.json")
    if not path.exists():  # Editable checkout
        path = path.parents[4] / "docs/survey/library.json"
    return Library(json.loads(path.read_text(encoding="utf-8")))


@lru_cache(maxsize=4)
def pinned(content: str) -> Library:
    return Library(json.loads(content))
