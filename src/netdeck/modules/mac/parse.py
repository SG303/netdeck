"""Parse pasted forwarding tables without contacting a switch."""

import hashlib
import re
import threading
from collections import OrderedDict, defaultdict
from dataclasses import dataclass, field
from typing import Literal, NamedTuple

from pydantic import BaseModel, Field

VERSION = 1
Format = Literal[
    "auto", "ios", "nxos", "vrp", "exos", "voss", "procurve", "cx", "comware", "list", "columns"
]
MAC = re.compile(
    r"(?i)(?<![\w:.-])(?:[\da-f]{12}|[\da-f]{6}-[\da-f]{6}|"
    r"(?:[\da-f]{2}[:-]){5}[\da-f]{2}|(?:[\da-f]{4}[.-]){2}[\da-f]{4})(?![\w:.-])"
)
HEAD = re.compile(
    r"(?i)^(?:[-+|=_\s]+$|\S*[#>]$|(?:\* )?\S{0,255} ?[#>] ?(?:show|display)\b|(?:show|display) "
    r"|mac[ -]?addr|mac\s+(?:vlan|age)|vlan\b|vid\b|ID\s+STATUS\s+ADDRESS|destination address"
    r"|address table"
    r"|total\b|number of |flags:|legend:|fdb aging|status and counters|displaying entries"
    r"|[a-z*+#()~-]+\s*[-=]\s+[a-z]|unicast entries|forwarding database)"
)
COUNT = re.compile(
    r"(?i)^(?:total(?:\s+(?:items displayed|mac addresses(?: for this criterion)?|entries))?"
    r"|number of mac addresses)\s*[:=]\s*(\d{1,8})\b"
)
INTERNAL = re.compile(
    r"(?i)^(?:cpu\d*|router|self|mgmt|switch|drop|discard|null0?|sup-eth\d+|vlan\d+)$"
)
KIND = re.compile(
    r"(?i)dynamic|static|secure|self|system|igmp|primary|permanent|drop|auth(?:en)?|"
    r"dot1x|mab|securestatic|securedynamic|sticky|cpu|router"
)
PORT = re.compile(r"[\w.:/-]{1,100}")
IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
LLDP_NEIGHBOR = re.compile(r"(?i)\b(?:bridge|switch|router|core|uplink|B|R|BR)\b")
SEPARATORS = str.maketrans("", "", ":.-")
_PARSE_CACHE_MAX = 32
_parse_cache: OrderedDict[tuple, Parsed] = OrderedDict()
_parse_lock = threading.Lock()


class Source(BaseModel):
    raw: str = Field(max_length=12_000_000)
    format: Format = "auto"
    columns: tuple[int, int, int] = (1, 2, 3)
    arp: str = Field(default="", max_length=6_000_000)
    lldp: str = Field(default="", max_length=1_000_000)
    exclude_static: bool = False
    excluded: list[str] = []
    accepted: bool = False


class Entry(NamedTuple):
    mac: str
    vlan: str
    port: str
    kind: str


@dataclass
class Parsed:
    format: str
    entries: list[Entry] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    duplicates: int = 0
    ips: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    warnings: list[str] = field(default_factory=list)

    @property
    def status(self):
        if not self.entries:
            return "failed"
        return "partial" if self.problems else "complete"


def normalize(mac: str) -> str:
    return bytes.fromhex(mac.translate(SEPARATORS)).hex(":").upper()


def detect(text: str) -> str:
    sample = text[:5000].lower()
    for pattern, name in [
        (r"secure\s+ntfy|[tf]\s+[tf]\s+(?:eth|po)\d", "nxos"),
        (r"vlan/vsi|learned-from|vlan/bd", "vrp"),
        (r"show fdb|vlan\s+name\s*\(|flags\s+port", "exos"),
        (r"mac-address-entry|vlan\s+status|vlan\s+id\s+mac\s+address|smlt", "voss"),
        (r"mac.address\s+port\s+vlan|status and counters", "procurve"),
        (r"state\s+port|state\s+interface|aging\s*$|vlan.*state.*(?:port|aging)", "comware"),
        (r"mac address\s+vlan\s+type|mac age-time", "cx"),
        (r"vlan\s+mac address|destination address\s+address type", "ios"),
    ]:
        if re.search(pattern, sample):
            return name
    for line in sample.splitlines():
        match = MAC.search(line)
        if not match:
            continue
        left, right = line[: match.start()].split(), line[match.end() :].split()
        if not left and not right:
            return "list"
        if left:
            if ":" in match[0] and ("learned" in line or re.search(r"\b\d+/\d+", line)):
                return "voss"
            return "ios"
        if len(match[0]) == 13:
            return "procurve"
        if "(" in line or len(right) >= 5 and ":" in match[0]:
            return "exos"
        if right and ("/" in right[0] or right[-1] in ("dynamic", "static", "authen")):
            return "vrp"
        return "comware" if "-" in match[0] else "cx"
    return "auto"


def fields(fmt: str, line: str, m: re.Match, columns: tuple[int, int, int]) -> tuple[str, str, str]:
    left, right = line[: m.start()].split(), line[m.end() :].split()
    if fmt == "list":
        if left or right:
            raise ValueError
        return "", "", ""
    if fmt == "columns":
        parts = re.split(r"[,;\t]", line) if re.search(r"[,;\t]", line) else line.split()
        a, b, c = columns
        if min(columns) < 0 or not a or parts[a - 1].strip() != m[0]:
            raise ValueError
        return parts[b - 1].strip() if b else "", parts[c - 1].strip() if c else "", ""
    if fmt in ("ios", "nxos"):
        if not left:
            return right[1], right[2], right[0]
        if len(right) < 2 or not KIND.fullmatch(right[0]):
            raise ValueError
        if len(right) == 3 and right[1].endswith(","):
            raise ValueError
        if len(right) > 2 and not any(
            p.isdigit() or p.lower() in ("yes", "no", "f", "t", "-", "~~~") or "ip" in p.lower()
            for p in right[1:-1]
        ):
            raise ValueError
        return left[-1], right[-1], right[0]
    if fmt == "vrp":
        return right[0].split("/")[0], right[1], right[2]
    if fmt == "procurve":
        return right[1] if len(right) > 1 else "", right[0], ""
    if fmt == "exos":
        tag = re.search(r"\(\s*(\d+)\s*\)", line)
        if tag:
            rest = line[tag.end() :].split()
            vlan = tag[1]
        else:
            vlan = right[1]
            rest = right[2:]
        if len(rest) < 3:
            raise ValueError
        return vlan, rest[-1], "".join(rest[1:-1])
    if fmt == "voss":
        if not left:
            raise ValueError
        status = left[1] if len(left) > 1 else right[0]
        for token in right:
            if "/" not in token:
                continue
            # VOSS uses slot/port with an optional sub-port.
            numbers = re.sub(r"(?i)^(?:port|mlt)[-:]?", "", token).split("/", 3)
            if len(numbers) in (2, 3) and all(re.fullmatch(r"[0-9]{1,5}", n) for n in numbers):
                return left[0], token, status
        # Logical interfaces such as MLT-1 have no slot number.
        port = right[0] if len(left) > 1 else right[1]
        if "/" in port:
            raise ValueError
        return left[0], port, status
    if fmt not in ("cx", "comware"):
        raise ValueError
    return right[0], right[2], right[1]


def _valid_ipv4(text: str) -> bool:
    if not text.isascii():
        return False
    parts = text.split(".")
    return len(parts) == 4 and all((len(p) == 1 or p[0] != "0") and int(p) <= 255 for p in parts)


def parse(source: Source) -> Parsed:
    key = (
        source.format,
        source.columns,
        source.exclude_static,
        hashlib.sha256(source.raw.encode()).digest(),
        hashlib.sha256(source.arp.encode()).digest(),
    )
    with _parse_lock:
        cached = _parse_cache.get(key)
        if cached is not None:
            _parse_cache.move_to_end(key)
            return cached
    result = _parse_uncached(source)
    with _parse_lock:
        _parse_cache[key] = result
        _parse_cache.move_to_end(key)
        if len(_parse_cache) > _PARSE_CACHE_MAX:
            _parse_cache.popitem(last=False)
    return result


def _parse_uncached(source: Source) -> Parsed:
    fmt = source.format if source.format != "auto" else detect(source.raw)
    result = Parsed(fmt)
    seen = set()
    count = None
    parsed = 0
    for i, line in enumerate(source.raw.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        m = MAC.search(line)
        if not m:
            if total := COUNT.match(line):
                count = int(total[1])
            elif not HEAD.match(" ".join(line.split())) or "more" in line.lower():
                result.problems.append(f"Zeile {i} · nicht erkannt")
            continue
        try:
            mac = normalize(m[0])
            vlan, port, kind = fields(fmt, line, m, source.columns)
            kind = kind.lower()
            if int(mac[:2], 16) & 1 or mac == "00:00:00:00:00:00":
                reason = "Multicast / Broadcast / Nulladresse"
            elif INTERNAL.fullmatch(port) or INTERNAL.fullmatch(kind):
                reason = "Switch-intern"
            elif source.exclude_static and (
                kind == "static" or fmt == "exos" and "s" in kind and "n" not in kind
            ):
                reason = "Statisch"
            else:
                reason = ""
            if not reason:
                if vlan:
                    if (
                        not vlan.isascii()
                        or not vlan.isdigit()
                        or len(vlan) > 5
                        or not 1 <= int(vlan) <= 4094
                    ):
                        raise ValueError
                    vlan = str(int(vlan))
                if (not port and fmt not in ("list", "columns")) or (
                    port and not PORT.fullmatch(port)
                ):
                    raise ValueError
                if (
                    MAC.search(line, m.end())
                    or port in ("-", "--")
                    or port.lower() in ("static", "dynamic", "learned")
                ):
                    raise ValueError
        except ValueError, IndexError:
            result.problems.append(f"Zeile {i} · MAC, VLAN oder Port prüfen")
            continue
        parsed += 1
        if reason:
            result.skipped.append(f"Zeile {i} · {mac} · {reason}")
        elif (mac, vlan, port) in seen:
            result.duplicates += 1
        else:
            seen.add((mac, vlan, port))
            result.entries.append(Entry(mac, vlan, port, kind))
    if count is not None and count != parsed:
        result.problems.append(f"Ausgabe unvollständig · {parsed} von {count} Zeilen erkannt")
    for i, line in enumerate(source.arp.splitlines(), 1):
        if not line.strip():
            continue
        m = MAC.search(line)
        if not m:
            if "address" in line.lower():
                continue
            result.warnings.append(f"ARP-Zeile {i} · nicht erkannt")
            continue
        ip = IPV4.search(line)
        if ip and _valid_ipv4(ip[0]):
            result.ips[normalize(m[0])].add(ip[0])
            continue
        result.warnings.append(f"ARP-Zeile {i} · nicht erkannt")
    return result


def preview(source: Source, peers: list[Source]) -> dict:
    data = parse(source)
    other = {e.mac for peer in peers for e in parse(peer).entries if e.port not in peer.excluded}
    ports = defaultdict(list)
    for entry in data.entries:
        if entry.port:
            ports[entry.port].append(entry)
    neighbors = set()
    for line in source.lldp.splitlines():
        if LLDP_NEIGHBOR.search(line):
            neighbors.update(line.split())
    hints = []
    for port, entries in ports.items():
        macs = {e.mac for e in entries}
        vlans = {e.vlan for e in entries if e.vlan}
        overlap = len(macs & other)
        reasons = []
        if len(macs) >= 20 and len(macs) * 4 >= len(data.entries):
            reasons.append("hoher MAC-Anteil")
        if len(vlans) >= 3:
            reasons.append("mehrere VLANs")
        if overlap >= 5 and overlap * 2 >= len(macs):
            reasons.append(f"{overlap} auch auf anderen Switches")
        if port in neighbors:
            reasons.append("LLDP-Netzwerkgerät")
        hints.append(
            dict(
                port=port,
                macs=len(macs),
                vlans=len(vlans),
                reasons=reasons,
                suggest=len(reasons) >= 2 or port in neighbors,
            )
        )
    warnings = list(data.warnings)
    if source.lldp.strip() and not neighbors.intersection(ports):
        warnings.append("LLDP · kein Netzwerkgerät einem lokalen Port zugeordnet")
    return dict(
        format=data.format,
        status=data.status,
        entries=data.entries,
        duplicates=data.duplicates,
        problems=data.problems,
        skipped=data.skipped,
        warnings=warnings,
        ports=sorted(hints, key=lambda h: (h["suggest"], h["macs"]), reverse=True),
    )
