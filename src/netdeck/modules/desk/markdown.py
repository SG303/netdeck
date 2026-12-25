"""Desk v1 Markdown metadata and compatibility conversion for unmarked ZIPs."""

from __future__ import annotations

import json
import re
import uuid
from datetime import date, datetime, timedelta
from pathlib import PurePosixPath

from . import store, tasks

FIELDS = ("id", "kind", *store.COLUMNS[:-1], "date", "created", "modified")
LIMITS = {"title": 300, "type": 60, "customer": 200, "ticket": 200, "person": 200}
BOOL = {"project", "starred"}


def slug(title: str) -> str:
    text = title.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    return re.sub("[^a-z0-9]+", "-", text)[:60].strip("-") or "notiz"


def render(entry: dict) -> str:
    header = ["---"]
    for key in FIELDS:
        value = entry[key]
        if value is None:
            continue
        encoded = (
            str(value)
            if key in ("follow_up", "date", "created", "modified")
            else json.dumps(value, ensure_ascii=False)
        )
        header.append(f"{key}: {encoded}")

    # Preserve a pre-existing ../ prefix as well as the usual images/ spelling.
    def relative(match: re.Match) -> str:
        if "](../" in match[0]:
            return match[0].replace("](../", "](.././", 1)
        return match[0].replace("](", "](../", 1)

    body = store.IMAGE_REF.sub(relative, entry["body"])
    return "\n".join([*header, "---", body])


def metadata(text: str, warnings: list[str], name: str) -> tuple[dict, str]:
    if not text.startswith("---\n"):
        return {}, text
    header, end, body = text.partition("\n---\n")
    if not end:
        if not text.endswith("\n---"):
            raise ValueError("Abschluss des Metadatenblocks fehlt")
        header = text[:-4]
    values = {}
    for line in header.split("\n")[1:]:
        if not line.strip():
            continue
        key, colon, raw = line.partition(":")
        key, raw = key.strip(), raw.strip()
        if not colon or not key or key in values:
            raise ValueError("Fehlerhafte oder doppelte Metadaten")
        if key not in FIELDS:
            warnings.append(f"{name}: Unbekanntes Feld «{key}» ignoriert.")
            continue
        if key in BOOL:
            if raw not in ("true", "false"):
                raise ValueError(f"{key}: true oder false erwartet")
            values[key] = raw == "true"
        else:
            if raw.startswith('"'):
                try:
                    raw = json.loads(raw)
                    raw.encode()
                except (ValueError, RecursionError) as exc:
                    raise ValueError(f"{key}: Ungültiger Text") from exc
            if any(c in raw for c in "\x00\r\n"):
                raise ValueError(f"{key}: Ungültiger Text")
            values[key] = raw
    return values, body


def parse(name: str, raw: bytes, stamp: str, warnings: list[str]) -> dict:
    text = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    if "\0" in text:
        raise ValueError("Ungültige Textdatei")
    fields, body = metadata(text, warnings, name)
    kind = fields.get("kind", "note")
    if kind not in ("daily", "task", "note"):
        raise ValueError("Unbekannte Art")
    for key in ("id", "in_project"):
        if key in fields and not re.fullmatch(tasks.UUID, fields[key]):
            raise ValueError(f"{key}: UUID erwartet")
    for key in ("date", "follow_up"):
        if key in fields:
            try:
                if date.fromisoformat(fields[key]).isoformat() != fields[key]:
                    raise ValueError
            except ValueError as exc:
                raise ValueError(f"{key}: Ungültiges Datum") from exc
    for key in ("created", "modified"):
        if key in fields:
            try:
                dt = datetime.fromisoformat(fields[key])
                if dt.utcoffset() != timedelta(0):
                    raise ValueError
                fields[key] = dt.isoformat(
                    timespec="milliseconds" if dt.microsecond % 1000 == 0 else "microseconds"
                )
            except ValueError as exc:
                raise ValueError(f"{key}: UTC-Zeitstempel erwartet") from exc
    if (kind == "daily") != ("date" in fields) or (kind == "daily" and not body.strip()):
        raise ValueError("Nur Tagesnotizen benötigen Datum und Inhalt")
    if fields.get("project") and (kind != "note" or fields.get("in_project")):
        raise ValueError("Ungültige Projektzuordnung")
    if (kind != "task" and fields.get("starred")) or (
        fields.get("follow_up") and fields.get("status") != "waiting"
    ):
        raise ValueError("Stern oder Nachfassdatum passt nicht zum Status")
    if kind != "note" and fields.get("type"):
        raise ValueError("Typ nur bei Notizen möglich")
    if kind == "daily":
        if (
            any(fields.get(k) for k in ("customer", "ticket", "person", "in_project"))
            or fields.get("status", "active") != "active"
        ):
            raise ValueError("Ungültige Felder für Tagesnotiz")
        fields["title"] = "Tagesnotiz " + date.fromisoformat(fields["date"]).strftime("%d.%m.%Y")
    fields.setdefault("title", PurePosixPath(name).stem)
    for key, limit in LIMITS.items():
        if len(fields.get(key, "")) > limit:
            raise ValueError(f"{key}: höchstens {limit} Zeichen")
    if "status" in fields and not fields["status"]:
        raise ValueError("Status fehlt")
    values = store.prepare("note" if kind == "daily" else kind, fields | {"body": body})
    created = fields.get("created", stamp)
    if "id" not in fields:
        warnings.append(f"{name}: Ohne ID. Erneuter Import kann Duplikate erzeugen.")
    return values | {
        "id": fields.get("id", str(uuid.uuid4())),
        "kind": kind,
        "date": fields.get("date"),
        "created": created,
        "modified": fields.get("modified", created),
    }


# Only local Markdown images and wiki syntax are eligible. Skip inline code,
# fenced blocks and indented code, including their delimiters.
TOKEN = re.compile(r"`+|!?\[\[[^\[\]\n]+\]\]|!\[[^\[\]\n]*\]\([^)\n]+\)")
NATIVE_IMAGE = re.compile(rf"!\[[^\]\n]*\]\(\.\./(?:\./)?images/{store.IMAGE_NAME}\)")


def convert(
    body: str, native: bool, titles: dict, pictures: dict, warnings: list[str], name: str
) -> str:
    if native:

        def local(match: re.Match) -> str:
            if "](.././" in match[0]:
                return match[0].replace("](.././", "](../", 1)
            return match[0].replace("](../", "](", 1)

        return NATIVE_IMAGE.sub(local, body)

    def replace(token: str) -> str:
        if token.startswith("!"):
            if token.startswith("![["):
                target = token[3:-2].split("|", 1)[0]
                alt = "!["
            else:
                alt, target = token[:-1].split("](", 1)
                if target.startswith("sketch:"):
                    return token
            filename = target.removeprefix("../").removeprefix("./")
            candidates = pictures.get(filename) or pictures.get(filename.rsplit("/", 1)[-1], set())
            if len(candidates) == 1 and ":" not in target:
                return f"{alt}](images/{next(iter(candidates))})"
            warnings.append(f"{name}: Bild fehlt oder ist nicht eindeutig: {target}")
        else:
            target, _, label = token[2:-2].partition("|")
            title = target.partition("#")[0].strip()
            ids = titles.get(title.casefold(), set())
            if len(ids) == 1:
                return f"[{tasks.escape_title(label or title)}](desk:{next(iter(ids))})"
            warnings.append(f"{name}: Linkziel fehlt oder ist nicht eindeutig: {title}")
        return token

    result = []
    fence = inline = ""

    def rewrite(match: re.Match) -> str:
        nonlocal inline
        token = match[0]
        if token.startswith("`"):
            if not inline or inline == token:
                inline = "" if inline else token
            return token
        return token if inline else replace(token)

    for line in body.split("\n"):
        if fence:
            if line.strip().startswith(fence) and not line.strip().strip(fence[0]):
                fence = ""
        elif match := tasks.FENCE.match(line):
            fence = match[1]
        elif not line.startswith(("    ", "\t")):
            line = TOKEN.sub(rewrite, line)
        result.append(line)
    return store.normalize_body("\n".join(result))
