"""Portable definitions, independent of projects and their customer data."""

import json
from copy import deepcopy
from functools import lru_cache
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import ConfigDict, Field, StringConstraints

from .inventory import ObjectKind, Record
from .library import Library, bundled
from .model import Answer, Create, Depth, initial, validate_answer
from .rules import Evaluation, identity
from .validate import offered

Id = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,109}$")]
Title = Annotated[str, StringConstraints(pattern=r"\S")]
Scope = Literal["project", "site", "object"]


class Definition(Record):
    model_config = ConfigDict(strict=True)
    id: Id


class Choice(Definition):
    label: Title


class Column(Choice):
    type: Literal["short_text", "number", "date", "single_choice"]
    choices: list[Choice] | None = None
    minimum: float | None = None


class Format(Record):
    type: str
    allow_unknown: bool = True
    unit: str | None = None
    object_type: Literal["room"] | None = None
    minimum: float | None = None
    choices: list[Choice] | None = None
    exclusive_choices: list[Id] | None = None
    columns: list[Column] | None = None


class Vendors(Record):
    current: list[Id]
    target: list[Id]


class Question(Definition):
    version: int = Field(ge=1)
    title: Title
    domain: Id
    topic: Id
    category: Literal["current_state", "target_state", "constraint"]
    scope: Scope
    object_type: ObjectKind | None = None
    phase: Literal["interview", "technical", "review"]
    activation: Literal["conditional"] | None = None
    answer: Format
    depth: Depth
    required: bool
    planning_critical: bool
    importance: Literal["high", "normal", "low"]
    visibility: Literal["internal", "customer", "review"]
    vendors: Vendors
    guidance: str | None = None
    knowledge: list[Id]
    sources: list[Id]
    platform: str | None = None
    hardware_family: str | None = None
    operating_mode: str | None = None


class Topic(Definition):
    title: Title
    domain: Id
    vendor: Id | None = None
    platform: str | None = None
    applies_to_domains: list[Id] | None = None


class Applicability(Record):
    family: str
    model: str | None = None
    release: str | None = None


class Note(Definition):
    version: int = Field(ge=1)
    title: Title
    text: Title
    classification: str
    sources: list[Id]
    applies_to: Applicability | None = None


class Template(Definition):
    name: Title
    description: str
    depth: Depth
    topics: list[Id]
    vendor_topics: list[Id]
    depth_overrides: dict[Id, Depth]
    agenda: list[Id]
    checklist: list[Id] | None = None


class Condition(Record):
    question: Id
    operator: str
    value: str | bool | int | float | list[str | int | float] | None = None


class Action(Record):
    type: str
    target: Id | None = None
    requires_acceptance: bool | None = None
    apply_to: str | None = None
    target_depth: Depth | None = None
    severity: Literal["conflict", "warning"] | None = None
    title: Title | None = None
    message: Title | None = None


class Rule(Definition):
    version: int = Field(ge=1)
    name: Title
    match: Literal["all", "any"]
    scope: Scope
    aggregation: Literal["local", "any", "all"]
    conditions: list[Condition]
    actions: list[Action]


class Addition(Record):
    generation: int
    revision: int
    question: Question | None = None
    promote: Id | None = None
    publish: bool = False


class Personal(Record):
    format_version: Literal["1.2"]
    templates: list[Template] = []
    topics: list[Topic] = []
    questions: list[Question] = []
    rules: list[Rule] = []
    knowledge: list[Note] = []


SECTIONS = ("templates", "topics", "questions", "rules", "knowledge")


class Draft(Record):
    revision: int
    generation: int
    personal: Personal


class Preview(Draft):
    template: str = ""
    focus: list[str] = []
    accepted: set[Id] = set()
    answers: dict[str, Answer] = {}


@lru_cache(maxsize=2)
def fingerprints(lib):
    return {item["id"]: identity(item) for section in SECTIONS for item in lib.data[section]}


def mark_seen(conn, lib):
    conn.execute("UPDATE survey_personal SET seen=? WHERE id=1", (json.dumps(fingerprints(lib)),))


def initialize_catalog(conn):
    mark_seen(conn, bundled())


def updates(db, lib):
    seen = json.loads(db.query_one("SELECT seen FROM survey_personal WHERE id=1")[0])
    latest = fingerprints(lib)
    return {key: "removed" for key in seen.keys() - latest.keys()} | {
        key: "changed" if key in seen else "new"
        for key, digest in latest.items()
        if seen.get(key) != digest
    }


def _remap(definitions, renamed):
    """Only rewrite library references, never labels, free text or answer values."""

    def ref(key):
        return renamed.get(key, key)

    for section in SECTIONS:
        for item in definitions.get(section, []):
            item["id"] = ref(item["id"])
            for field in ("topics", "vendor_topics", "agenda", "checklist", "knowledge"):
                if field in item:
                    item[field] = [ref(v) for v in item[field]]
            if "depth_overrides" in item:
                item["depth_overrides"] = {ref(k): v for k, v in item["depth_overrides"].items()}
            if "topic" in item:
                item["topic"] = ref(item["topic"])
            for condition in item.get("conditions", []):
                condition["question"] = ref(condition["question"])
            for action in item.get("actions", []):
                if "target" in action:
                    action["target"] = ref(action["target"])


def current(db, base):
    """Rebase stored overrides on read. Pinned projects and imports stay untouched."""
    revision, raw = db.query_one("SELECT revision,definitions FROM survey_personal WHERE id=1")
    return revision, _rebase(base, raw)


def saved(db, base):
    revision, raw = db.query_one("SELECT revision,definitions FROM survey_personal WHERE id=1")
    return _saved(base, revision, raw)


@lru_cache(maxsize=2)
def _saved(base, revision, raw):
    # A restore can reuse a revision with different overrides. Include the
    # stored overrides in the key, never a mutable draft or the full catalog.
    definitions = _rebase(base, raw)
    return revision, definitions, combine(base, definitions)


def _rebase(base, raw):
    definitions = json.loads(raw)
    originals = definitions.pop("_originals", {})
    note_links = definitions.pop("_note_links", {})
    renamed = {}
    for section in SECTIONS:
        if not definitions.get(section):
            continue
        latest = {v["id"]: v for v in base.data[section]}
        for item in definitions[section]:
            key = item["id"]
            if key.startswith("personal."):
                continue
            if key not in latest:
                renamed[key] = "personal." + section + "." + identity(section, key)
                continue
            old = originals.get(key)
            standard = latest[key]
            if old:
                for field in old.keys() | standard.keys():
                    if item.get(field) == old.get(field):
                        if field in standard:
                            item[field] = deepcopy(standard[field])
                        else:
                            item.pop(field, None)
            if section == "questions" and "choices" in item["answer"]:
                # Older installations did not record the prior standard.
                known = {c["id"] for c in item["answer"]["choices"]}
                if old:
                    known.update(c["id"] for c in old["answer"].get("choices", []))
                item["answer"]["choices"] += [
                    c for c in standard["answer"].get("choices", []) if c["id"] not in known
                ]
            if section == "questions" and "columns" in item["answer"]:
                # Standard columns cannot be removed, so a missing one is new.
                known = {c["id"] for c in item["answer"]["columns"]}
                item["answer"]["columns"] += [
                    deepcopy(c)
                    for c in standard["answer"].get("columns", [])
                    if c["id"] not in known
                ]
    if renamed:
        # Keep a customized retired hint reachable from its surviving questions.
        questions = {q["id"]: q for q in definitions.get("questions", [])}
        for qid, hints in note_links.items():
            kept = [k for k in hints if k in renamed]
            if not kept or qid not in base.questions:
                continue
            if qid not in questions:
                questions[qid] = deepcopy(base.questions[qid])
                definitions.setdefault("questions", []).append(questions[qid])
            links = questions[qid]["knowledge"]
            links.extend(k for k in kept if k not in links)
        _remap(definitions, renamed)
    _prune(base, definitions)
    return definitions


def _prune(base, definitions):
    """Drop references that a catalog update made invalid. Everything else stays."""
    qs = base.questions | {q["id"]: q for q in definitions.get("questions", [])}
    notes = {n["id"] for n in base.data["knowledge"] + definitions.get("knowledge", [])}

    def usable(condition):
        q = qs.get(condition["question"])
        if not q:
            return False
        value = condition.get("value")
        values = value if isinstance(value, list) else [value]
        choices = {c["id"] for c in q["answer"].get("choices", [])}
        return value is None or not choices or choices.issuperset(values)

    for template in definitions.get("templates", []):
        for field in ("agenda", "checklist"):
            if template.get(field):
                template[field] = [
                    k
                    for k in template[field]
                    if k in qs and offered(template, qs[k], field == "agenda")
                ]
    rules = []
    for rule in definitions.get("rules", []):
        conditions = [c for c in rule["conditions"] if usable(c)]
        rule["actions"] = [
            a
            for a in rule["actions"]
            if a.get("target") not in base.data["metadata"]["retired_ids"]
        ]
        # Without one of its conditions an AND rule would fire too often.
        if conditions == rule["conditions"] or conditions and rule["match"] == "any":
            rule["conditions"] = conditions
            if rule["actions"]:
                rules.append(rule)
    if "rules" in definitions:
        definitions["rules"] = rules
    replaced = {r["id"] for r in rules}
    activated = {
        a.get("target")
        for r in rules + [r for r in base.data["rules"] if r["id"] not in replaced]
        for a in r["actions"]
    }
    for q in definitions.get("questions", []):
        q["knowledge"] = [k for k in q["knowledge"] if k in notes]
        # A kept copy of a retired follow-up has lost its trigger.
        if q["id"].startswith("personal.") and q["id"] not in activated:
            q.pop("activation", None)


def write(conn, revision, definitions, base):
    # Store the previous standard only for changed entries. Never export it.
    overrides = {item["id"] for section in SECTIONS for item in definitions.get(section, [])}
    originals = {
        v["id"]: v for section in SECTIONS for v in base.data[section] if v["id"] in overrides
    }
    questions = {q["id"]: q for q in definitions.get("questions", [])}
    links = {}
    for key, q in base.questions.items():
        hints = [v for v in questions.get(key, q)["knowledge"] if v in originals]
        if hints:
            links[key] = hints
    definitions = dict(definitions, _originals=originals, _note_links=links)
    result = conn.execute(
        """UPDATE survey_personal SET revision=revision+1,definitions=?
        WHERE id=1 AND revision=?""",
        (json.dumps(definitions, ensure_ascii=False), revision),
    )
    if not result.rowcount:
        raise HTTPException(409, "Die Bibliothek wurde zwischenzeitlich geändert. Bitte neu laden.")


def same_format(before, after):
    if any(before.get(k) != after.get(k) for k in ("scope", "object_type")):
        return False
    old, new = before["answer"], after["answer"]
    return all(old.get(k) == new.get(k) for k in ("type", "unit", "object_type"))


def compatible(before, after):
    fields = {f["id"]: f["type"] for f in after["answer"].get("columns", [])}
    return same_format(before, after) and all(
        fields.get(c["id"]) == c["type"] for c in before["answer"].get("columns", [])
    )


def validate_question(q):
    spec = q["answer"]
    kind = spec["type"]
    if (q["scope"] == "object") != ("object_type" in q):
        raise ValueError(q["id"])
    if not q["title"].endswith("?"):
        raise ValueError("Fragetext mit Fragezeichen abschliessen.")
    if ("choices" in spec) != (kind in {"single_choice", "multiple_choice"}) or (
        ("columns" in spec) != (kind == "table")
    ):
        raise ValueError("Antwortformat und Auswahlmöglichkeiten prüfen.")
    if kind == "object_reference" and q["scope"] != "object":
        raise ValueError(q["id"])
    for col in spec.get("columns", []):
        if col["type"] == "single_choice":
            choices = col["choices"]
            if len(choices) < 2 or len({v["id"] for v in choices}) != len(choices):
                raise ValueError(q["id"])
    if any(f["id"] in ("constructor", "prototype") for f in spec.get("columns", [])):
        raise ValueError(q["id"])


def combine(base, personal, previous=None):
    """Validate complete effective definitions, retaining default order."""
    if not any(personal.get(k) for k in SECTIONS):
        return base
    data = base.data.copy()
    try:
        for section in SECTIONS:
            patch = personal.get(section, [])
            ids = [x["id"] for x in patch]
            entries = {x["id"]: x for x in data[section]}
            if len(set(ids)) != len(ids):
                raise ValueError("Doppelte Kennung")
            for item in patch:
                key = item["id"]
                if key not in entries and not key.startswith("personal." + section + "."):
                    raise ValueError(key)
                entries[key] = item
            data[section] = list(entries.values())
        old = {q["id"]: q for q in (previous or {}).get("questions", [])}
        for q in personal.get("questions", []):
            validate_question(q)
            prev = base.questions.get(q["id"]) or old.get(q["id"])
            if q["id"] == "lan.ports.strategy" and (
                {v["id"] for v in q["answer"]["choices"]}
                - {v["id"] for v in prev["answer"]["choices"]}
            ):
                raise ValueError("Die Portberechnung unterstützt nur die vorgegebenen Methoden.")
            if prev and not compatible(prev, q):
                raise ValueError(
                    f"{q['id']} · Für Typ, Einheit oder Bezug eine neue Frage erstellen"
                )
        qs = {q["id"]: q for q in data["questions"]}
        topics = {t["id"]: t for t in data["topics"]}
        for t in personal.get("templates", []):
            if any("vendor" in topics[k] for k in t["topics"]) or len(set(t["topics"])) != len(
                t["topics"]
            ):
                raise ValueError(t["id"])
        for rule in personal.get("rules", []):
            inputs = [qs[c["question"]] for c in rule["conditions"]]
            if len({q.get("object_type") for q in inputs if q["scope"] == "object"}) > 1:
                raise ValueError(rule["id"])
            for action in rule["actions"]:
                if action["type"] == "raise_finding" and not action.get("severity"):
                    raise ValueError(rule["id"])
                if action["type"] == "suggest_task" and not action.get("requires_acceptance"):
                    raise ValueError(rule["id"])
        return Library(data)
    except (KeyError, ValueError, TypeError, IndexError) as exc:
        detail = str(exc)
        if "nodes are in a cycle" in detail:
            detail = "Zirkuläre Regel · " + " → ".join(exc.args[1])
        elif "unavailable in" in detail:
            key, template = detail.split(" unavailable in ")
            name = next(t["name"] for t in data["templates"] if t["id"] == template)
            detail = f"«{name}» · Thema, Tiefe oder Phase von «{qs[key]['title']}» prüfen."
        elif "Missing or duplicate agenda" in detail:
            detail = "Eine Vorlage braucht mindestens eine Gesprächsfrage und eindeutige Einträge."
        elif "incompatible input scope" in detail:
            detail = "Bitte nur Fragen desselben Bezugs mit Projektfragen kombinieren."
        elif "unsupported object relation" in detail:
            detail = "Zwischen diesen Objekttypen ist keine eindeutige Zuordnung möglich."
        elif "invalid condition value" in detail:
            detail = f"{detail.split(':')[0]} · Vergleichswert und Antwortoptionen prüfen."
        elif "duplicate trigger" in detail:
            detail = "Gleicher Auslöser vorhanden. Aktion der bestehenden Regel hinzufügen."
        elif "Duplicate question wording" in detail:
            detail = "Dieser Fragetext existiert bereits."
        elif "No trigger for" in detail:
            detail = "Bedingte Frage ohne auslösende Regel · " + detail.split()[-1]
        elif isinstance(exc, KeyError):
            detail = f"Verweis fehlt · {detail}"
        raise HTTPException(422, f"Bibliothek prüfen · {detail}") from exc


def simulate(lib, draft):
    """Exercise the production evaluator with one fictional site and one item per kind."""
    template = draft.template or next(iter(lib.templates))
    site = "f" * 32
    objects = {}
    for i, kind in enumerate(
        (
            "rack",
            "switch",
            "link",
            "room",
            "device",
            "access_point",
            "interface",
            "building",
            "floor",
        )
    ):
        objects[str(i) * 32] = dict(
            site=site,
            kind=kind,
            name=kind,
            details={},
            quantity=1,
            parent=None,
            rack="0" * 32 if kind == "switch" else None,
            fibers=["2" * 32] if kind == "switch" else [],
        )
    sites = {site: "Demo"}
    try:
        fields = initial(Create(name="Demo", customer="Demo", template=template), lib)
        fields.scope.include = draft.focus
        answers = {}
        for key, a in draft.answers.items():
            validate_answer(lib, key, a, sites, objects)
            answers[key] = a.model_dump()
        accepted = {key: {"status": "accepted"} for key in draft.accepted}
        result = Evaluation(lib, fields, sites, objects, answers, set(), accepted).result()
        return dict(rows=result["rows"], entries=result["entries"], objects=objects)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
