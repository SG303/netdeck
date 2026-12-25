"""The only place that recognises tasks in Markdown (issue #25, decisions 7 and 11a).

The parser works line by line and never rewrites a body; line patches change
exactly one line and are refused when that line is no longer what the client saw.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

STAR = " \u2b50"
DUE = " \u23f3 "
SUFFIX = re.compile(r" (?:(\u2b50)|\u23f3\ufe0f? ?(\d{4}-\d\d-\d\d))\ufe0f?$")
GENERAL = "Allgemein"
UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"

FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*?))?(?:[ \t]+#+)?[ \t]*$")
LIST_ITEM = re.compile(r"^([ \t]*)([-*+]|\d{1,9}[.)])(?:[ \t]|$)")
TASK = re.compile(r"^([ \t]*)([-*+]|\d{1,9}[.)]) \[([ xX])\][ \t]+(\S.*)$")
REFERENCE = re.compile(
    rf"^([ \t]*)([-*+]|\d{{1,9}}[.)])[ \t]+\[((?:\\.|[^\]\\])*)\]\(desk:({UUID})\)[ \t]*$"
)


@dataclass(frozen=True)
class Line:
    """A checkbox task or a task reference at a 0-based line index."""

    line: int
    text: str
    done: bool
    starred: bool
    phase: str
    position: int
    ref: str | None = None
    due: str | None = None


def split_suffixes(text: str) -> tuple[str, str | None, bool]:
    """Task text, date and star; both markers stand at the end, in any order."""
    due, starred = None, False
    while match := SUFFIX.search(text):
        if match.group(1):
            if starred:
                break
            starred = True
        else:
            try:
                valid = date.fromisoformat(match.group(2)).isoformat()
            except ValueError:
                break
            if due:
                break
            due = valid
        text = text[: match.start()].rstrip()
    return text, due, starred


def indent(line: str) -> int:
    return len(line.expandtabs(4)) - len(line.expandtabs(4).lstrip(" "))


def parse(body: str) -> list[Line]:
    out: list[Line] = []
    phase = GENERAL
    fence = ""
    in_list = False  # the previous non-empty line is a list item or its continuation
    for number, raw in enumerate(body.split("\n")):
        if fence:
            if raw.strip().startswith(fence) and raw.strip().strip(fence[0]) == "":
                fence = ""
            continue
        opening = FENCE.match(raw)
        if opening:
            fence = opening.group(1)
            in_list = False
            continue
        if not raw.strip():
            continue
        stripped = raw.lstrip(" \t")
        if stripped[0] in "><":
            in_list = False
            continue
        if indent(raw) >= 4 and not in_list:
            continue
        heading = HEADING.match(raw)
        if heading:
            phase = (heading.group(2) or "").strip() or GENERAL
            in_list = False
            continue
        item = LIST_ITEM.match(raw)
        in_list = bool(item) or (in_list and indent(raw) > 0)
        task = TASK.match(raw)
        if task:
            text, due, starred = split_suffixes(task.group(4).rstrip())
            if text:
                done = task.group(3) != " "
                out.append(Line(number, text, done, starred, phase, len(out), due=due))
            continue
        ref = REFERENCE.match(raw)
        if ref:
            title = re.sub(r"\\(.)", r"\1", ref.group(3))
            out.append(Line(number, title, False, False, phase, len(out), ref.group(4)))
    return out


def toggled(raw: str) -> str:
    task = TASK.match(raw)
    if not task:
        raise ValueError(raw)
    start = task.start(3)
    return raw[:start] + (" " if task.group(3) != " " else "x") + raw[start + 1 :]


def starred(raw: str) -> str:
    """Adds or removes the star suffix (U+FE0F is never written)."""
    start, text, due, star = parts(raw)
    return start + text + (DUE + due if due else "") + ("" if star else STAR)


def dated(raw: str, due: str | None) -> str:
    """Sets, changes or removes the date suffix; the star stays last."""
    start, text, _, star = parts(raw)
    return start + text + (DUE + due if due else "") + (STAR if star else "")


def reworded(raw: str, text: str) -> str:
    """Another task text; date and star stay unless the new text brings its own."""
    start, _, due, star = parts(raw)
    text, new_due, new_star = split_suffixes(text)
    due = new_due or due
    return start + text + (DUE + due if due else "") + (STAR if star or new_star else "")


def parts(raw: str) -> tuple[str, str, str | None, bool]:
    task = TASK.match(raw)
    if not task:
        raise ValueError(raw)
    return raw[: task.start(4)], *split_suffixes(task.group(4).rstrip())


def escape_title(title: str) -> str:
    return re.sub(r"[\\\[\]]", r"\\\g<0>", title)


def reference_line(raw: str, task_id: str, title: str) -> str:
    """The promoted line: same indentation and marker, a link instead of a checkbox."""
    task = TASK.match(raw)
    if not task:
        raise ValueError(raw)
    return f"{task.group(1)}{task.group(2)} [{escape_title(title)}](desk:{task_id})"


def insert_point(lines: list[str], heading: int) -> tuple[int, str]:
    """Where "+ Task" adds a line for the phase that starts at `heading` (-1: before
    the first heading), and the line's prefix (decision 26a)."""
    parsed = parse("\n".join(lines))
    starts = [i for i, _ in headings(lines)]
    end = next((h for h in starts if h > heading), len(lines))
    inside = [t for t in parsed if heading < t.line < end]
    if inside:
        # The phase's top level: nested tasks belong to the item above them.
        top = min(indent(lines[t.line]) for t in inside)
        last = [t.line for t in inside if indent(lines[t.line]) == top][-1]
        task = TASK.match(lines[last]) or REFERENCE.match(lines[last])
        assert task is not None
        level = indent(lines[last])
        after = last
        while after + 1 < end and lines[after + 1].strip() and indent(lines[after + 1]) > level:
            after += 1
        marker = task.group(2)
        if marker[0].isdigit():
            marker = f"{int(marker[:-1]) + 1}{marker[-1]}"
        return after + 1, f"{task.group(1)}{marker} [ ] "
    after = heading
    for i in range(heading + 1, end):
        if lines[i].strip():
            after = i
    return after + 1, "- [ ] "


def headings(lines: list[str]) -> list[tuple[int, str]]:
    """ATX headings outside code fences, as (line index, text)."""
    found, fence = [], ""
    for number, raw in enumerate(lines):
        if fence:
            if raw.strip().startswith(fence) and raw.strip().strip(fence[0]) == "":
                fence = ""
            continue
        opening = FENCE.match(raw)
        if opening:
            fence = opening.group(1)
            continue
        heading = HEADING.match(raw)
        if heading:
            found.append((number, (heading.group(2) or "").strip() or GENERAL))
    return found
