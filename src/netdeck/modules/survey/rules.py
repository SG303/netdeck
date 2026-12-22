"""Evaluate the pinned library against effective answers. Never change an answer."""

import hashlib
import json
from collections import defaultdict

from . import sizing
from .model import active_questions, is_done
from .validate import DEPTHS

# This check combines two existing answers, including in older pinned catalogs.
CONTINUOUS = {
    "id": "check.continuous",
    "name": "Durchgehender Betrieb ohne Wartungsfenster",
    "scope": "site",
    "aggregation": "local",
    "match": "all",
    "conditions": [
        {"question": "ops.support.hours", "operator": "equals", "value": "continuous"},
        {"question": "ops.change.window", "operator": "equals", "value": False},
    ],
    "actions": [
        {
            "type": "raise_finding",
            "severity": "warning",
            "message": "Durchgehender Betrieb ohne vereinbartes Wartungsfenster.",
        }
    ],
}

# Follow-up wording is kept separate from the evidence and never sent to the customer.
FOLLOW_UP = {
    "rule.wlan.objective_roam_wlan.method_without_walk": "Test mit bewegtem Endgerät planen.",
    "rule.nac.target_tls_nac.pki_no": "Zuständigkeit für die Zertifikatsverteilung klären.",
    "rule.security.critical_yes_ops.window_no": "Testfenster mit Produktionsleitung klären.",
    "rule.passive.diverse_yes_passive.path_yes": "Eine getrennte Trasse mit dem Betreiber prüfen.",
    "rule.nac.gap": "Fehlende Funktion und zulässige Alternativen mit dem Kunden klären.",
    "rule.power.conflict": "Unabhängigkeit der beiden Stromkreise beim Betreiber abklären.",
    "check.continuous": "Unterbruchfreie Umstellung oder ein freigegebenes Ausnahmefenster klären.",
}


def matches(condition, answer, kind=None):
    """Inactive and unconfirmed inputs are None. An active blank is an empty dict."""
    if answer is None:
        return False
    op = condition["operator"]
    state = answer.get("state", "unanswered")
    if op in ("unknown", "na", "unanswered", "clarify"):
        return state == op
    if op in ("empty", "absent") and state == "unanswered":
        return True
    if state != "answered":
        return False
    value = answer["value"]
    expected = condition.get("value")
    if op == "answered":
        return kind != "document_request" or value != "outstanding"
    if op in ("available", "outstanding"):
        return value == op
    if op in ("equals", "not_equals"):
        same = set(value) == set(expected) if isinstance(expected, list) else value == expected
        return same if op == "equals" else not same
    if op in ("contains", "not_contains"):
        return (expected in value) == (op == "contains")
    if op == "starts_with":
        return value.startswith(expected)
    if op in ("less_than", "before"):
        return value < expected
    if op in ("greater_than", "after"):
        return value > expected
    if op == "between":
        return expected[0] <= value <= expected[1]
    if op == "overlaps":
        return value[0] <= expected[1] and expected[0] <= value[1]
    if op == "above":
        return value[0] > expected
    if op == "below":
        return value[1] < expected
    if op == "row_count":
        return len(value) == expected
    if op in ("empty", "non_empty", "present", "absent"):
        return bool(value) == (op in ("non_empty", "present"))
    raise ValueError(f"Unsupported operator: {op}")


def identity(*parts):
    content = json.dumps(parts, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(content.encode()).hexdigest()[:32]


class Evaluation:
    def __init__(self, lib, fields, sites, objects, answers, blocked, reviews):
        self.lib = lib
        self.fields = fields
        self.sites = list(sites) or ["project"]
        self.objects = objects
        self.by_kind = defaultdict(list)
        for key, obj in objects.items():
            self.by_kind[obj["kind"]].append(key)
        self.answers = answers
        self.blocked = blocked
        self.reviews = reviews
        self.base = active_questions(fields, lib)
        self.active = {}
        self.reasons = defaultdict(list)
        self.required = set()
        self.entries = {}
        self.rules = list(lib.data["rules"])
        if all(c["question"] in lib.questions for c in CONTINUOUS["conditions"]):
            self.rules.append(CONTINUOUS)
        for qid in self.base:
            for ctx in self.contexts(lib.questions[qid]):
                self.active[ctx + ":" + qid] = None

    def contexts(self, q):
        if q["scope"] == "project":
            return ["project"]
        if q["scope"] == "site":
            return self.sites
        return self.by_kind[q["object_type"]]

    def destinations(self, origin, q, relation=None):
        if q["scope"] == "project":
            return ["project"]
        if origin == "project":
            return self.contexts(q)
        source = self.objects.get(origin)
        site = source["site"] if source else origin
        if q["scope"] == "site":
            return [site]
        if not source:
            return [k for k in self.contexts(q) if self.objects[k]["site"] == site]
        if relation == "rack_switches":
            return [k for k in self.contexts(q) if self.objects[k].get("rack") == origin]
        if relation == "parent_rack":
            return [source["rack"]] if source.get("rack") else []
        if relation == "uplink_fibers":
            return [
                k
                for k, o in self.objects.items()
                if o["kind"] == "link"
                and o["details"].get("uplink", True)
                and o["details"].get("action") != "remove"
                and (
                    k in source.get("fibers", [])
                    or origin in (o["details"].get("a"), o["details"].get("b"))
                )
            ]
        return [origin] if source["kind"] == q["object_type"] else []

    def source(self, key):
        context, qid = key.split(":")
        if key not in self.answers and self.lib.questions[qid]["scope"] == "site":
            return "project:" + qid
        return key

    def read(self, key):
        if key not in self.active or key in self.blocked:
            return None
        return self.answers.get(self.source(key), {})

    def triggers(self, rule):
        inputs = rule["conditions"]
        scope = rule["scope"]
        driver = next(
            self.lib.questions[c["question"]]
            for c in inputs
            if self.lib.questions[c["question"]]["scope"] == scope
        )
        contexts = self.contexts(driver)
        matched = {}
        for ctx in contexts:
            facts = []
            for c in inputs:
                q = self.lib.questions[c["question"]]
                origin = "project" if q["scope"] == "project" else ctx
                key = origin + ":" + q["id"]
                if matches(c, self.read(key), q["answer"]["type"]):
                    facts.append(key)
            if facts and (rule["match"] == "any" or len(facts) == len(inputs)):
                matched[ctx] = list(dict.fromkeys(facts))
        if rule["aggregation"] == "local":
            return matched.items()
        if not matched or (rule["aggregation"] == "all" and len(matched) != len(contexts)):
            return []
        return [("project", [k for group in matched.values() for k in group])]

    def members(self, action):
        topic = action["target"]
        scope = self.fields.scope
        depth = action.get("target_depth", scope.overrides.get(topic, scope.depth))
        for q in self.lib.questions.values():
            if q["topic"] != topic or q.get("activation"):
                continue
            if action["type"] == "activate_topic" or DEPTHS.index(q["depth"]) <= DEPTHS.index(
                depth
            ):
                yield q

    def destinations_for(self, ctx, action):
        if action["type"] in ("activate_topic", "suggest_depth"):
            questions = self.members(action)
        else:
            questions = [self.lib.questions[action["target"]]]
        for q in questions:
            if q["id"] in self.fields.scope.exclude:
                continue
            for dest in self.destinations(ctx, q, action.get("apply_to")):
                yield dest + ":" + q["id"]

    def fire(self, rule, ctx, inputs, action, collect):
        kind = action["type"]
        target = action.get("target")
        reason = dict(rule=rule["id"], title=rule["name"], inputs=inputs)
        # Hashed only where it is used; most activations need no entry.
        parts = (kind, ctx, target or action.get("title") or action.get("message"))
        if kind in (
            "activate_question",
            "require_question",
            "request_document",
            "activate_topic",
            "suggest_depth",
        ):
            targets = list(self.destinations_for(ctx, action))
            if kind in ("activate_topic", "suggest_depth"):
                key = identity(*parts)
                accepted = self.reviews.get(key, {}).get("status") == "accepted"
                if collect and (accepted or any(t not in self.active for t in targets)):
                    self.entry(key, ctx, action, reason)
                if not accepted:
                    return
            for dest in targets:
                self.active[dest] = None
                if collect and reason not in self.reasons[dest]:
                    self.reasons[dest].append(reason)
                if kind == "require_question":
                    self.required.add(dest)
        elif collect:
            if kind == "raise_finding" and any(
                self.read(k).get("state") != "answered" for k in inputs
            ):
                return
            self.entry(identity(*parts), ctx, action, reason)

    def entry(self, key, ctx, action, reason):
        entry = self.entries.setdefault(key, dict(action, context=ctx, reasons=[]))
        if reason not in entry["reasons"]:
            entry["reasons"].append(reason)

    def resolve(self):
        # Activations are additive. Rebuild from the template on each save. Collect
        # evidence only after convergence so an OR rule also explains later matches.
        for collect in (False, True):
            while True:
                before = len(self.active)
                for rule in self.rules:
                    for ctx, inputs in self.triggers(rule):
                        for action in rule["actions"]:
                            self.fire(rule, ctx, inputs, action, collect)
                if collect or len(self.active) == before:
                    break

    def advisor(self):
        for key, entry in self.entries.items():
            if entry["type"] == "raise_finding":
                facts = []
                for reason in entry["reasons"]:
                    for k in reason["inputs"]:
                        a = self.read(k)
                        facts.append((reason["rule"], k, a["state"], a["value"]))
                key = identity(key, facts)
                rule = entry["reasons"][0]["rule"]
                entry["next"] = FOLLOW_UP.get(
                    rule,
                    "Freigabe der Cloud-Verwaltung oder ein anderes Betriebsmodell klären."
                    if rule.startswith("rule.management.")
                    else "Vorgaben mit dem Kunden abgleichen.",
                )
            yield dict(entry, id=key)

    def row(self, key):
        ctx, qid = key.split(":")
        q = self.lib.questions[qid]
        source = self.source(key)
        answer = self.answers.get(source, {})
        pending = key in self.blocked
        return dict(
            id=qid,
            context=ctx,
            source=source.split(":")[0],
            done=not pending and is_done(q, answer),
            pending=pending,
            required=q["required"] or key in self.required,
            reasons=self.reasons.get(key, []),
        )

    def result(self):
        self.resolve()
        rows = [self.row(k) for k in self.active]
        shared = []
        for qid in dict.fromkeys(self.base + [r["id"] for r in rows]):
            q = self.lib.questions[qid]
            if q["scope"] == "object":
                continue
            if q["scope"] == "site" and self.sites != ["project"]:
                keys = [s + ":" + qid for s in self.sites]
                if not all(k in self.active for k in keys):
                    continue
                row = self.row("project:" + qid)
                if any(k in self.blocked and self.source(k) == "project:" + qid for k in keys):
                    row.update(pending=True, done=False)
                row["required"] |= any(k in self.required for k in keys)
                row["reasons"] = [reason for k in keys for reason in self.reasons.get(k, [])]
                shared.append(row)
            else:
                shared.append(self.row("project:" + qid))
        quantities = sizing.calculate(self)
        return dict(
            sizing=quantities,
            active=list(dict.fromkeys(self.base + [r["id"] for r in rows])),
            rows=rows,
            shared=shared,
            total=len(rows),
            done=sum(r["done"] for r in rows),
            required=sum(r["required"] and not r["done"] for r in rows),
            later=sum(bool(self.answers.get(self.source(k), {}).get("later")) for k in self.active),
            entries=[*self.advisor(), *sizing.findings(quantities, self.objects, identity)],
        )

    def retained(self):
        """Persist a per-effective-answer lock, including inherited values at individual sites."""
        roots = set(active_questions(self.fields, self.lib, ignore_depth=True))
        retained = set()
        for key, answer in self.answers.items():
            if answer["state"] == "unanswered":
                continue
            ctx, qid = key.split(":")
            q = self.lib.questions[qid]
            contexts = self.sites if ctx == "project" and q["scope"] == "site" else [ctx]
            # A copied default can be shadowed by overrides at every site.
            if key in self.blocked and ctx == "project" and q["scope"] == "site":
                retained.add(key)
            for context in contexts:
                effective = context + ":" + qid
                if self.source(effective) != key:
                    continue
                if effective in self.blocked or (effective not in self.active and qid not in roots):
                    retained.add(effective)
        return retained
