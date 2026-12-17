"""Assessment records. Notes, comments and provenance are always internal."""

from datetime import date
from typing import Annotated, Literal

from pydantic import Field, JsonValue, StringConstraints

from .inventory import Item, Key, Plan, Record
from .library import Library
from .photos import Photo
from .validate import DEPTHS

Depth = Literal["compact", "standard", "detailed"]
Name = Annotated[str, StringConstraints(min_length=1, max_length=180, pattern=r"\S")]


class Scope(Record):
    depth: Depth
    topics: list[str]
    overrides: dict[str, Depth] = {}
    expanded: list[str] = []
    current: list[str] = []
    target: list[str] = []
    include: list[str] = []
    exclude: list[str] = []


class Position(Record):
    inventory: bool = False
    view: Literal["interview", "technical", "review", "all"] = "interview"
    context: str = "project"
    topic: str = ""
    question: str = ""


class Create(Record):
    name: Name
    customer: Name
    template: str
    appointment: date | None = None


class Fields(Create):
    review_import: bool = False
    summary: str = ""
    contacts: str = ""
    goals: str = ""
    constraints: str = ""
    notes: str = ""
    status: Literal["prep", "active", "pending", "closed"] = "prep"
    plan: Plan = Plan()
    scope: Scope
    position: Position = Position()


class Answer(Record):
    state: Literal["unanswered", "answered", "unknown", "na", "clarify"] = "unanswered"
    value: JsonValue = None
    comment: str = ""
    later: bool = False
    priority: Literal["", "must", "should", "optional"] = ""
    visibility: Literal["customer", "review", "internal"] | None = None
    origin: str = ""


class Review(Record):
    status: Literal["open", "investigating", "resolved", "accepted", "na", "dismissed"]
    reason: str = ""


class Task(Record):
    context: str
    question: str
    suggestion: Key | None = None
    description: Annotated[str, StringConstraints(pattern=r"\S")]
    owner: Literal["customer", "internal", "vendor", "third_party"] = "internal"
    approved: bool = False
    contact: str = ""
    priority: Literal["high", "normal", "low"] = "normal"
    due: date | None = None
    status: Literal["open", "investigating", "resolved", "na"] = "open"
    outcome: str = ""


class Changes(Record):
    revision: int = Field(ge=1)
    fields: dict[str, JsonValue] = {}
    sites: dict[Key, Name | None] = {}
    objects: dict[Key, Item | None] = {}
    answers: dict[str, Answer | None] = {}
    reviews: dict[Key, Review] = {}
    tasks: dict[Key, Task | None] = {}
    confirm: list[str] = []
    photos: dict[Key, Photo | None] = {}
    generation: int | None = None


def initial(data: Create, lib: Library) -> Fields:
    t = lib.templates.get(data.template)
    if not t:
        raise ValueError("Unbekannte Vorlage.")
    scope = Scope(depth=t["depth"], topics=t["topics"], overrides=t["depth_overrides"])
    return Fields(**data.model_dump(), scope=scope)


def active_questions(fields: Fields, lib: Library, *, ignore_depth=False) -> list[str]:
    scope = fields.scope
    t = lib.templates.get(fields.template)
    topics = set(scope.topics)
    platforms = set(scope.current + scope.target)
    if (
        not t
        or not (topics | platforms | set(scope.overrides) | set(scope.expanded))
        <= lib.topics.keys()
        or any("vendor" not in lib.topics[k] for k in platforms)
        or any("vendor" in lib.topics[k] for k in topics)
        or not set(scope.include + scope.exclude) <= lib.questions.keys()
    ):
        raise ValueError("Ungültige Themen- oder Fragenauswahl.")
    agenda = set(t["agenda"])
    checklist = set(t.get("checklist", []))
    selected = []
    for key, q in lib.questions.items():
        topic = q["topic"]
        if key in scope.exclude:
            continue
        if key in scope.include:
            selected.append(key)
            continue
        if q.get("activation") or topic not in topics | platforms:
            continue
        if not ignore_depth and DEPTHS.index(q["depth"]) > DEPTHS.index(
            scope.overrides.get(topic, scope.depth)
        ):
            continue
        if topic in platforms:
            if not any(
                topic in getattr(scope, side) and q["vendors"][side]
                for side in ("current", "target")
            ):
                continue
        elif topic in t["topics"] and topic not in scope.expanded:
            if q["phase"] == "interview" and key not in agenda:
                continue
            if q["phase"] != "interview" and "checklist" in t and key not in checklist:
                continue
        selected.append(key)
    order = {k: i for i, k in enumerate(t["agenda"] + t.get("checklist", []))}
    return sorted(selected, key=lambda k: order.get(k, len(order)))


def valid_value(spec, value, rooms):
    kind = spec["type"]
    if kind == "boolean":
        return type(value) is bool
    if kind == "number":
        return type(value) in (int, float) and spec.get("minimum", -1e15) <= value <= spec.get(
            "maximum", 1e15
        )
    if kind == "range":
        return (
            isinstance(value, list)
            and len(value) == 2
            and all(valid_value({**spec, "type": "number"}, v, rooms) for v in value)
            and value[0] <= value[1]
        )
    if kind == "table":
        columns = {c["id"]: c for c in spec["columns"]}
        return (
            isinstance(value, list)
            and 0 < len(value) <= 1000
            and all(
                isinstance(row, dict)
                and row
                and row.keys() <= columns.keys()
                and all(valid_value(columns[k], v, rooms) for k, v in row.items())
                for row in value
            )
        )
    if kind == "multiple_choice":
        return (
            isinstance(value, list)
            and value
            and all(isinstance(v, str) for v in value)
            and len(set(value)) == len(value)
            and set(value) <= {c["id"] for c in spec["choices"]}
            and (len(value) == 1 or not set(value).intersection(spec.get("exclusive_choices", [])))
        )
    if not isinstance(value, str) or not value.strip():
        return False
    if kind == "single_choice":
        return value in {c["id"] for c in spec["choices"]}
    if kind == "date":
        return date.fromisoformat(value).isoformat() == value
    if kind == "object_reference":
        return value in rooms
    if kind == "document_request":
        return value in {"available", "outstanding"}
    return kind in {"short_text", "long_text"} and len(value) <= 32000


def validate_answer(lib, key, answer, sites, objects):
    context, _, qid = key.partition(":")
    q = lib.questions.get(qid)
    if not q or not (
        context == "project"
        and q["scope"] != "object"
        or context in sites
        and q["scope"] == "site"
        or context in objects
        and q.get("object_type") == objects[context]["kind"]
    ):
        raise ValueError("Frage und Geltungsbereich passen nicht zusammen.")
    if not answer:
        return
    if answer.origin and answer.origin not in lib.data["metadata"]["origins"]:
        raise ValueError("Unbekannte Herkunft.")
    if answer.state == "answered":
        rooms = set()
        if q["answer"]["type"] == "object_reference":
            rooms = {
                k
                for k, v in objects.items()
                if v["kind"] == "room" and v["site"] == objects[context]["site"]
            }
        try:
            valid = valid_value(q["answer"], answer.value, rooms)
        except ValueError:
            valid = False
        if not valid:
            raise ValueError(f"Ungültige Eingabe für «{q['title']}»")
    elif (
        answer.state == "unanswered"
        and q["answer"]["type"] == "range"
        and isinstance(answer.value, list)
        and len(answer.value) == 2
        and answer.value.count(None) == 1
        and all(
            v is None or valid_value({**q["answer"], "type": "number"}, v, set())
            for v in answer.value
        )
    ):
        return  # Autosave one endpoint without counting the range as complete.
    elif answer.value is not None:
        raise ValueError("Nur beantwortete Fragen dürfen einen Wert enthalten.")


def is_done(question, answer):
    return answer.get("state") in ("answered", "na") and not (
        question["answer"]["type"] == "document_request" and answer.get("value") == "outstanding"
    )
