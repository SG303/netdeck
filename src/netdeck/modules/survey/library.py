"""The source checkout and the installed wheel share one catalog."""

import hashlib
import json
import threading
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path

from .validate import check


class Library:
    def __init__(self, data, *, content=None):
        check(data)
        self.data = data
        self.questions = {q["id"]: q for q in data["questions"]}
        self.templates = {t["id"]: t for t in data["templates"]}
        self.topics = {t["id"]: t for t in data["topics"]}
        self.content = content or json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        self.digest = hashlib.sha256(self.content.encode()).hexdigest()


@lru_cache(maxsize=1)
def bundled() -> Library:
    path = Path(__file__).with_name("library.json")
    if not path.exists():  # Editable checkout
        path = path.parents[4] / "docs/survey/library.json"
    return Library(json.loads(path.read_text(encoding="utf-8")))


# Cache only validated immutable snapshots. Never retain a reader connection.
_snapshots: OrderedDict[str, Library] = OrderedDict()
_lock = threading.Lock()


def remember(lib: Library) -> Library:
    with _lock:
        _snapshots[lib.digest] = lib
        _snapshots.move_to_end(lib.digest)
        if len(_snapshots) > 16:
            _snapshots.popitem(last=False)
    return lib


def pinned(conn, digest: str) -> Library:
    with _lock:
        if digest in _snapshots:
            _snapshots.move_to_end(digest)
            return _snapshots[digest]
    # Cold reads may come from a restored database. Check once before sharing.
    content = conn.execute(
        "SELECT content FROM survey_libraries WHERE digest=?", (digest,)
    ).fetchone()[0]
    lib = Library(json.loads(content), content=content)
    if lib.digest != digest:
        raise ValueError("Survey library digest mismatch")
    return remember(lib)
