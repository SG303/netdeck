"""Every German message has a code and an English text, and nothing else changed for clients."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

from conftest import make_client
from netdeck import messages
from netdeck.app import LANGUAGE_KEY

PACKAGE = Path(messages.__file__).parent
# Messages in English: for the terminal, the log, agents and the check of the library.
ENGLISH = {"validate.py", "drawing.py", "probe.py", "lifecycle.py", "update.py", "update_helper.py"}
ENGLISH |= {
    "cli.py",
    "agent.py",
    "security.py",
    "config.py",
    "db.py",
    "brand.py",
    "library.py",
    "rules.py",
}
LISTS = {"warnings", "problems", "skipped", "conflicts", "errors", "reasons"}


def _text(node: ast.AST | None, names: dict[str, ast.AST]) -> str | None:
    """The message an expression gives, with X for every value."""
    if isinstance(node, ast.Name):
        node = names.get(node.id)
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "X" for v in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return (_text(node.left, names) or "X") + (_text(node.right, names) or "X")
    return None


def _messages(path: Path) -> list[tuple[int, str]]:
    tree = ast.parse(path.read_text("utf-8"))
    names = {
        n.targets[0].id: n.value
        for n in ast.walk(tree)
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
    }
    found: list[tuple[int, str | None]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = getattr(node.func, "id", getattr(node.func, "attr", ""))
            if name == "HTTPException" and len(node.args) > 1:
                found.append((node.lineno, _text(node.args[1], names)))
            elif name in ("ValueError", "ParseError", "BackupError") and node.args:
                found.append((node.lineno, _text(node.args[0], names)))
            elif name == "append" and node.args:
                owner = node.func.value
                if getattr(owner, "id", getattr(owner, "attr", "")) in LISTS:
                    found.append((node.lineno, _text(node.args[0], names)))
        elif isinstance(node, ast.Assign) and getattr(node.targets[0], "attr", "") == "message":
            found.append((node.lineno, _text(node.value, names)))
    return [(line, text) for line, text in found if text and re.search("[A-Za-z]{3}", text)]


def test_every_message_of_the_server_is_in_the_catalog():
    # In English on purpose: only agents and other programs get these.
    known = {
        "Invalid stop token",
        "This server cannot be stopped this way.",
        "Open the sketch in netdeck to generate its preview, or use sketch_get.",
        "The saved sketch preview is unreadable. Use sketch_get.",
        "Zeile X · X · X",  # one entry for each reason, see below
    }
    missing = [
        f"{path.relative_to(PACKAGE)}:{line} {text}"
        for path in sorted(PACKAGE.rglob("*.py"))
        if path.name not in ENGLISH
        for line, text in _messages(path)
        if not messages.code(text) and text not in known
    ]
    assert missing == []
    for reason in ("Multicast / Broadcast / Nulladresse", "Switch-intern", "Statisch"):
        assert messages.code(f"Zeile 3 · 00:00:5E:00:53:01 · {reason}")


def test_catalog_is_consistent():
    entries = messages.catalog()
    assert len({e["code"] for e in entries}) == len(entries)
    for entry in entries:
        german, english = (sorted(re.findall(r"\{(\w+)\}", entry[k])) for k in ("de", "en"))
        assert german == english, entry["code"]
        assert messages.code(entry["de"]) == entry["code"]
        assert "ß" not in entry["de"]


def test_the_most_specific_message_wins():
    assert messages.code("Ungültig: Port 99999") == "ping.row_invalid_port"
    assert messages.code("Ungültig: Adresse fehlt") == "ping.row_invalid"
    assert messages.code("Something else") is None


def test_errors_keep_their_text_and_get_a_code(client):
    response = client.get("/api/m/mac/plans/999")
    assert response.status_code == 404
    assert response.json() == {"detail": "Migration nicht gefunden.", "code": "mac.not_found"}
    # Unknown fields and values are reported as before.
    assert isinstance(client.post("/api/m/mac/plans", json={"name": 1}).json()["detail"], list)


@pytest.mark.parametrize("existed", [False, True])
def test_only_a_new_installation_follows_the_browser(cfg, fake_network, existed):
    index = cfg.static_dir / "index.html"
    index.write_text('<!doctype html><html lang="de-CH"><body>netdeck</body></html>', "utf-8")
    with make_client(cfg) as client:
        if existed:  # as a database from before there was a choice
            with client.app.state.core.db.write() as conn:
                conn.execute("DELETE FROM settings WHERE key = ?", (LANGUAGE_KEY,))
    with make_client(cfg) as client:
        for path in ("/", "/index.html", "/settings"):
            marked = 'data-language="browser"' in client.get(path).text
            assert marked is not existed
