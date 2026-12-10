"""Target import: pasted lines, CSV files and sshawk JSON results.

Every input row yields a `Row` with a check result; nothing is dropped
silently. Invalid and duplicate rows are reported and only skipped when the
user confirms it.
"""

from __future__ import annotations

import csv
import io
import ipaddress
import json
import re
from dataclasses import dataclass, field

MAX_TARGETS_PER_SESSION = 1024
MAX_ACTIVE_TARGETS = 2048
MAX_INPUT_BYTES = 1_000_000
MAX_NETWORK_PREFIX = 22  # networks up to /22 (1022 hosts)
MAX_NAME_LEN = 120

_HOSTNAME = re.compile(
    r"^(?=.{1,253}$)(?!-)[a-z0-9-]{1,63}(?<!-)(\.(?!-)[a-z0-9-]{1,63}(?<!-))*\.?$", re.I
)
_RANGE_SHORT = re.compile(r"^(\d{1,3}\.\d{1,3}\.\d{1,3}\.)(\d{1,3})-(\d{1,3})$")
_RANGE_FULL = re.compile(r"^(\d{1,3}(?:\.\d{1,3}){3})-(\d{1,3}(?:\.\d{1,3}){3})$")


@dataclass(frozen=True)
class TargetSpec:
    address: str
    name: str = ""
    port: int | None = None

    @property
    def key(self) -> tuple[str, int | None]:
        return (self.address.lower(), self.port)

    @property
    def method(self) -> str:
        return f"TCP {self.port}" if self.port else "ICMP"


@dataclass
class Row:
    line: int
    raw: str
    status: str  # ok | range | invalid | duplicate
    message: str
    address: str = ""
    name: str = ""
    method: str = ""
    targets: list[TargetSpec] = field(default_factory=list)


@dataclass
class ParseResult:
    rows: list[Row]

    @property
    def targets(self) -> list[TargetSpec]:
        return [t for r in self.rows if r.status in ("ok", "range") for t in r.targets]

    @property
    def invalid(self) -> int:
        return sum(1 for r in self.rows if r.status == "invalid")

    @property
    def duplicates(self) -> int:
        return sum(1 for r in self.rows if r.status == "duplicate")

    def as_dict(self) -> dict:
        return {
            "rows": [
                {
                    "line": r.line,
                    "status": r.status,
                    "message": r.message,
                    "address": r.address,
                    "name": r.name,
                    "method": r.method,
                    "count": len(r.targets),
                }
                for r in self.rows
            ],
            "ready": len(self.targets),
            "invalid": self.invalid,
            "duplicates": self.duplicates,
        }


class ParseError(ValueError):
    pass


def parse(
    fmt: str, content: str, existing: set[tuple[str, int | None]] | None = None
) -> ParseResult:
    if len(content.encode("utf-8")) > MAX_INPUT_BYTES:
        raise ParseError("Die Eingabe ist zu gross (höchstens 1 MB).")
    if fmt == "paste":
        entries = list(_paste_entries(content))
    elif fmt == "csv":
        entries = list(_csv_entries(content))
    elif fmt == "sshawk":
        entries = list(_sshawk_entries(content))
    else:
        raise ParseError("Unbekanntes Format.")
    return _check(entries, existing or set())


# Each entry: (line number, raw text, address, name, port text)
Entry = tuple[int, str, str, str, str]


def _paste_entries(content: str):
    for number, raw in enumerate(content.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = line.split()
        address = tokens[0]
        rest = tokens[1:]
        port = ""
        # A trailing number is the TCP port; with a leading zero ("Dock 01")
        # it belongs to the name, since ports are not written that way.
        if rest and rest[-1].isdigit() and not rest[-1].startswith("0"):
            port = rest.pop()
        yield (number, raw, address, " ".join(rest), port)


_ADDRESS_COLS = ("address", "adresse", "ip", "host", "hostname", "ziel", "target")
_NAME_COLS = ("name", "bezeichnung", "description", "beschreibung", "label")
_PORT_COLS = ("port", "tcp", "tcp-port", "tcp_port", "tcpport")


def _csv_entries(content: str):
    content = content.lstrip("﻿")
    sample = content[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.reader(io.StringIO(content), delimiter=delimiter)
    rows = list(reader)
    if not rows:
        return
    header = [c.strip().lower() for c in rows[0]]
    columns = (0, 1, 2)
    start = 0
    if any(h in _ADDRESS_COLS for h in header):
        columns = (
            _find(header, _ADDRESS_COLS),
            _find(header, _NAME_COLS),
            _find(header, _PORT_COLS),
        )
        start = 1
    for index, cells in enumerate(rows[start:], start=start + 1):
        if not any(c.strip() for c in cells):
            continue
        address, name, port = (_cell(cells, c) for c in columns)
        if address.startswith("#"):
            continue
        yield (index, delimiter.join(cells), address, name, port)


def _find(header: list[str], names: tuple[str, ...]) -> int | None:
    for i, h in enumerate(header):
        if h in names:
            return i
    return None


def _cell(cells: list[str], index: int | None) -> str:
    if index is None or index >= len(cells):
        return ""
    return cells[index].strip()


def _sshawk_entries(content: str):
    try:
        document = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ParseError("Die Datei ist kein gültiges JSON.") from exc
    devices = document.get("devices") if isinstance(document, dict) else document
    if not isinstance(devices, list):
        raise ParseError("Keine sshawk-Ergebnisdatei: das Feld «devices» fehlt.")
    for number, device in enumerate(devices, start=1):
        if not isinstance(device, dict):
            yield (number, str(device)[:200], "", "", "")
            continue
        address = str(device.get("host") or "").strip()
        name = str(device.get("hostname") or "").strip()
        yield (number, address, address, name, "")


def _check(entries: list[Entry], existing: set[tuple[str, int | None]]) -> ParseResult:
    rows: list[Row] = []
    seen: dict[tuple[str, int | None], int] = {}
    for number, raw, address, name, port_text in entries:
        name = _clean_name(name)
        row = Row(line=number, raw=raw[:500], status="ok", message="OK", address=address, name=name)
        port: int | None = None
        if port_text:
            port = int(port_text) if port_text.isdigit() else -1
            if not 1 <= port <= 65535:
                row.status, row.message = "invalid", f"Ungültig: Port {port_text}"
                rows.append(row)
                continue
        row.method = f"TCP {port}" if port else "ICMP"
        try:
            addresses = expand_address(address)
        except ValueError as exc:
            row.status, row.message, row.method = "invalid", f"Ungültig: {exc}", ""
            rows.append(row)
            continue
        targets = [
            TargetSpec(a, _range_name(name, i, len(addresses)), port)
            for i, a in enumerate(addresses, start=1)
        ]
        duplicate = next((t for t in targets if t.key in seen or t.key in existing), None)
        if duplicate is not None:
            first = seen.get(duplicate.key)
            row.status = "duplicate"
            row.message = (
                f"Doppelt: wie Zeile {first}" if first else "Doppelt: schon in der Sitzung"
            )
            rows.append(row)
            continue
        for t in targets:
            seen[t.key] = number
        row.targets = targets
        if len(targets) > 1:
            row.status = "range"
            row.message = f"Bereich: {len(targets)} Ziele"
            row.address = f"{targets[0].address}–{targets[-1].address}"
            if name:
                row.name = f"{targets[0].name} bis {targets[-1].name}"
        rows.append(row)
    rows.sort(key=lambda r: (0 if r.status in ("invalid", "duplicate") else 1, r.line))
    return ParseResult(rows)


def _clean_name(name: str) -> str:
    name = "".join(ch for ch in name if ch.isprintable()).strip()
    return name[:MAX_NAME_LEN]


def _range_name(name: str, index: int, total: int) -> str:
    if total == 1 or not name:
        return name
    width = max(2, len(str(total)))
    return f"{name}{index:0{width}d}"


def expand_address(text: str) -> list[str]:
    """One address, a hostname, an IPv4 range or an IPv4 network up to /22."""
    text = text.strip()
    if not text:
        raise ValueError("Adresse fehlt")
    if "/" in text:
        try:
            network = ipaddress.ip_network(text, strict=False)
        except ValueError:
            raise ValueError(f"kein gültiges Netz {text}") from None
        if network.version != 4:
            raise ValueError("IPv6-Netze werden nicht unterstützt")
        if network.prefixlen < MAX_NETWORK_PREFIX:
            raise ValueError(f"Netz grösser als /{MAX_NETWORK_PREFIX}")
        hosts = list(network.hosts()) if network.prefixlen < 31 else list(network)
        return [str(h) for h in hosts]
    match = _RANGE_SHORT.match(text) or _RANGE_FULL.match(text)
    if match:
        if match.re is _RANGE_SHORT:
            first = f"{match.group(1)}{match.group(2)}"
            last = f"{match.group(1)}{match.group(3)}"
        else:
            first, last = match.group(1), match.group(2)
        try:
            start = ipaddress.IPv4Address(first)
            end = ipaddress.IPv4Address(last)
        except ValueError:
            raise ValueError(f"kein gültiger Bereich {text}") from None
        if end < start:
            raise ValueError("Bereich endet vor dem Anfang")
        count = int(end) - int(start) + 1
        if count > MAX_TARGETS_PER_SESSION:
            raise ValueError(f"Bereich mit mehr als {MAX_TARGETS_PER_SESSION} Adressen")
        return [str(ipaddress.IPv4Address(int(start) + i)) for i in range(count)]
    try:
        return [str(ipaddress.ip_address(text.strip("[]")))]
    except ValueError:
        pass
    if re.fullmatch(r"[\d.]+", text):
        raise ValueError(f"keine gültige IP-Adresse {text}")
    if not _HOSTNAME.match(text):
        raise ValueError(f"kein gültiger Hostname {text[:60]}")
    return [text.lower().rstrip(".")]


def is_hostname(address: str) -> bool:
    try:
        ipaddress.ip_address(address)
    except ValueError:
        return True
    return False
