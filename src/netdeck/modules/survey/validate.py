"""Validate versioned survey libraries before use."""

import json
from datetime import date
from graphlib import TopologicalSorter

SECTIONS = (
    "domains",
    "topics",
    "questions",
    "knowledge",
    "rules",
    "profiles",
    "templates",
    "sources",
)
DEPTHS = ("compact", "standard", "detailed")
SCOPE_RELATIONS = {
    ("project", "site"): "sites",
    ("project", "object"): "objects",
    ("site", "project"): "project_once",
    ("site", "object"): "objects",
    ("object", "project"): "project_once",
    ("object", "site"): "parent_site",
}
OBJECT_RELATIONS = {
    ("rack", "switch"): "rack_switches",
    ("switch", "rack"): "parent_rack",
    ("switch", "link"): "uplink_fibers",
}
ANSWER_TYPES = {
    "boolean",
    "single_choice",
    "multiple_choice",
    "short_text",
    "long_text",
    "number",
    "date",
    "range",
    "table",
    "object_reference",
    "document_request",
}
STATE_TESTS = {"unknown", "na", "unanswered", "answered", "clarify"}
TESTS = {
    "equals": {"boolean", "single_choice", "multiple_choice", "number"},
    "not_equals": {"boolean", "single_choice", "multiple_choice"},
    "contains": {"multiple_choice", "short_text", "long_text"},
    "not_contains": {"multiple_choice"},
    "starts_with": {"short_text", "long_text"},
    "less_than": {"number"},
    "greater_than": {"number"},
    "between": {"number", "date"},
    "before": {"date"},
    "after": {"date"},
    "overlaps": {"range"},
    "above": {"range"},
    "below": {"range"},
    "row_count": {"table"},
    "empty": {"table"},
    "non_empty": {"table"},
    "present": {"object_reference"},
    "absent": {"object_reference"},
    "outstanding": {"document_request"},
    "available": {"document_request"},
}
TARGETS = {
    "activate_topic": "topics",
    "activate_question": "questions",
    "require_question": "questions",
    "suggest_depth": "topics",
    "request_document": "questions",
    "show_guidance": "knowledge",
}


def check_relation(rule, action, objects, destination):
    origin = rule["scope"]
    expected = SCOPE_RELATIONS.get((origin, destination["scope"]))
    if origin == destination["scope"] == "object":
        target = destination["object_type"]
        if len(objects) != 1:
            raise ValueError(f"{rule['id']}: ambiguous source object")
        source = next(iter(objects))
        if source != target:
            expected = OBJECT_RELATIONS.get((source, target))
            if not expected:
                raise ValueError(f"{rule['id']}: unsupported object relation")
    if action.get("apply_to") != expected:
        raise ValueError(f"{rule['id']}: invalid apply_to for {action['target']}")


def offered(template, q, interview):
    """Whether a template can list this question in its agenda or checklist."""
    depth = template["depth_overrides"].get(q["topic"], template["depth"])
    return (
        q["topic"] in template["topics"]
        and interview == (q["phase"] == "interview")
        and not q.get("activation")
        and DEPTHS.index(q["depth"]) <= DEPTHS.index(depth)
    )


def check(data):
    index = {}
    seen = set(data["metadata"]["retired_ids"])
    for section in SECTIONS:
        items = data[section]
        index[section] = {item["id"]: item for item in items}
        if not items or len(index[section]) != len(items):
            raise ValueError(f"Duplicate or missing entries in {section}")
        if seen.intersection(index[section]):
            raise ValueError(f"Reused identifier in {section}")
        seen.update(index[section])
    qs = index["questions"]
    topics = index["topics"]
    vendors = data["metadata"]["vendors"].keys()
    if len({q["title"] for q in qs.values()}) != len(qs):
        raise ValueError("Duplicate question wording")
    if data["metadata"]["format_version"] != "1.2":
        raise ValueError("Unsupported library version")
    if data["metadata"]["content_version"] != data["changelog"][0]["version"]:
        raise ValueError("Missing changelog entry")
    for source in data["sources"]:
        if not source["url"].startswith("https://") or not source["checked_on"]:
            raise ValueError(source["id"])
    for note in data["knowledge"]:
        if note["classification"] not in data["metadata"]["guidance_classes"]:
            raise ValueError(note["id"])
    for topic in topics.values():
        if (
            topic["domain"] not in index["domains"]
            or set(topic.get("applies_to_domains", [])) - index["domains"].keys()
            or ("vendor" in topic and topic["vendor"] not in vendors)
        ):
            raise ValueError(topic["id"])
    for template in data["templates"]:
        if (
            not template["topics"]
            or template["depth"] not in DEPTHS
            or set(template["depth_overrides"].values()) - set(DEPTHS)
            or any(topics[t]["domain"] != "vendor" for t in template["vendor_topics"])
        ):
            raise ValueError(template["id"])
        agenda = template["agenda"]
        selected = agenda + template.get("checklist", [])
        if not agenda or len(selected) != len(set(selected)):
            raise ValueError(f"Missing or duplicate agenda entry in {template['id']}")
        for key in selected:
            if not offered(template, qs[key], key in agenda):
                raise ValueError(f"{key} unavailable in {template['id']}")
    for q in qs.values():
        answer = q["answer"]
        if (
            topics[q["topic"]]["domain"] != q["domain"]
            or not q["title"].endswith("?")
            or q["scope"] not in {"site", "object", "project"}
            or q["depth"] not in DEPTHS
            or q["phase"] not in data["metadata"]["phases"]
            or answer["type"] not in ANSWER_TYPES
            or set(q["vendors"]["current"] + q["vendors"]["target"]) - vendors
            or (q["scope"] == "object" and not q.get("object_type"))
            or q["visibility"] not in {"customer", "review", "internal"}
        ):
            raise ValueError(q["id"])
        kind = answer["type"]
        if kind in ("multiple_choice", "single_choice", "table"):
            fields = answer["columns" if kind == "table" else "choices"]
            ids = {f["id"] for f in fields if f["label"]}
            if (
                len(ids) != len(fields)
                or len(fields) < 2
                or set(answer.get("exclusive_choices", [])) - ids
            ):
                raise ValueError(q["id"])
        elif kind in ("range", "number") and not answer.get("unit"):
            raise ValueError(q["id"])
    for section in ("knowledge", "questions", "templates", "profiles"):
        for item in data[section]:
            for key in ("sources", "topics", "knowledge", "rules", "questions", "domains"):
                missing = set(item.get(key, [])) - index[key].keys()
                if missing:
                    raise ValueError(f"{item['id']} has missing {key}: {missing}")
            if set(item.get("depth_overrides", {})) - set(item.get("topics", [])):
                raise ValueError(item["id"])
    graph = TopologicalSorter()
    activated = set()
    signatures = set()
    for rule in data["rules"]:
        if (
            not rule["conditions"]
            or not rule["actions"]
            or rule["scope"] not in {"project", "site", "object"}
            or rule["match"] not in {"any", "all"}
            or rule["aggregation"] not in {"local", "any", "all"}
        ):
            raise ValueError(rule["id"])
        signature = (
            rule["scope"],
            rule["aggregation"],
            rule["match"] if len(rule["conditions"]) > 1 else "all",
            tuple(sorted(json.dumps(c, sort_keys=True) for c in rule["conditions"])),
        )
        if signature in signatures:
            raise ValueError(f"{rule['id']}: duplicate trigger")
        signatures.add(signature)
        inputs = []
        for condition in rule["conditions"]:
            inputs.append(condition["question"])
            answer = qs[condition["question"]]["answer"]
            op = condition["operator"]
            if set(condition) - {"question", "operator", "value"}:
                raise ValueError(f"{rule['id']}: nested conditions")
            if op in STATE_TESTS:
                continue
            if answer["type"] not in TESTS.get(op, set()):
                raise ValueError(f"{rule['id']}: incompatible {op}")
            if op in {"outstanding", "available", "present", "absent", "empty", "non_empty"}:
                continue
            value = condition.get("value")
            kind = answer["type"]
            if op in ("between", "overlaps"):
                if not isinstance(value, list) or len(value) != 2:
                    raise ValueError(f"{rule['id']}: expected two endpoints")
                values = value
            elif kind == "multiple_choice" and op in ("equals", "not_equals"):
                if not isinstance(value, list) or not value:
                    raise ValueError(f"{rule['id']}: expected choice list")
                values = value
            else:
                values = [value]
            for v in values:
                if (
                    kind == "boolean"
                    and type(v) is not bool
                    or kind in ("number", "range")
                    and type(v) not in (int, float)
                    or kind == "table"
                    and (type(v) is not int or v < 0)
                    or kind in ("date", "short_text", "long_text")
                    and not isinstance(v, str)
                    or "choices" in answer
                    and v not in [c["id"] for c in answer["choices"]]
                ):
                    raise ValueError(
                        f"{rule['id']} · {condition['question']}: invalid condition value"
                    )
                if kind == "date":
                    date.fromisoformat(v)
            if op in ("between", "overlaps") and values[0] > values[1]:
                raise ValueError(f"{rule['id']}: reversed endpoints")
        scopes = {qs[k]["scope"] for k in inputs}
        if rule["scope"] not in scopes or scopes - {"project", rule["scope"]}:
            raise ValueError(f"{rule['id']}: incompatible input scope")
        objects = {qs[k]["object_type"] for k in inputs if qs[k]["scope"] == "object"}
        for action in rule["actions"]:
            kind = action["type"]
            if "apply_to" in action and TARGETS.get(kind) not in {"questions", "topics"}:
                raise ValueError(f"{rule['id']}: unexpected apply_to")
            if kind == "suggest_task" and action["title"]:
                continue
            if kind == "raise_finding" and action["message"]:
                continue
            target = action["target"]
            item = index[TARGETS[kind]][target]
            if kind == "suggest_depth" and (
                action.get("target_depth") not in DEPTHS or not action.get("requires_acceptance")
            ):
                raise ValueError(f"{rule['id']}: invalid depth suggestion")
            if TARGETS[kind] == "questions":
                check_relation(rule, action, objects, item)
            elif TARGETS[kind] == "topics" and "apply_to" in action:
                for member in qs.values():
                    if member["topic"] == target:
                        check_relation(rule, action, objects, member)
            if kind == "request_document" and item["answer"]["type"] != "document_request":
                raise ValueError(f"{rule['id']}: invalid document target")
            if kind in ("activate_question", "request_document", "require_question"):
                activated.add(target)
                graph.add(target, *inputs)
            if kind == "activate_topic":
                if not action.get("requires_acceptance"):
                    raise ValueError(f"{rule['id']}: topic needs confirmation")
                for q in qs.values():
                    if q["topic"] == target and not q.get("activation"):
                        graph.add(q["id"], *inputs)
    graph.prepare()
    for q in qs.values():
        if q.get("activation") == "conditional" and q["id"] not in activated:
            raise ValueError(f"No trigger for {q['id']}")
