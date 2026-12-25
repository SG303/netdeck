"""Selective copying to a new assessment. Keys are local to each project."""

import json
from typing import Literal

from fastapi import HTTPException

from . import photos
from .inventory import Key, Record, check_objects
from .model import Answer, Create, validate_answer
from .personal import same_format


class Selection(Record):
    source: int
    revision: int
    generation: int
    sites: set[Key] = set()
    objects: set[Key] = set()
    answers: set[str] = set()
    photos: set[Key] = set()
    fields: set[Literal["goals", "constraints"]] = set()


class Start(Create):
    reuse: Selection | None = None


def prepare(selection, previous, original, lib, fields):
    """Require explicit selection of dependencies. Never copy private free text."""
    if original["fields"].get("review_import"):
        raise ValueError("Zuerst die frühere Übernahme prüfen.")
    if not any(
        (selection.sites, selection.objects, selection.answers, selection.photos, selection.fields)
    ):
        raise ValueError("Bitte mindestens einen Eintrag wählen.")
    fields.review_import = True
    for key in selection.fields:
        setattr(fields, key, original["fields"][key])
    sites = {k: original["sites"][k] for k in selection.sites}
    objects = {k: original["objects"][k] for k in selection.objects}
    for item in objects.values():
        d = item["details"]
        d.pop("notes", None)
        d.pop("corrections", None)
        item["fibers"] = [key for key in item["fibers"] if key in objects]
    check_objects(sites, objects)
    answers = {}
    blocked = set()
    for key in selection.answers:
        context, _, qid = key.partition(":")
        if qid not in lib.questions or not same_format(previous.questions[qid], lib.questions[qid]):
            raise ValueError("Frage oder Antworttyp nicht mehr kompatibel.")
        q = lib.questions[qid]
        a = Answer.model_validate(original["answers"][key])
        if a.state == "unanswered":
            raise ValueError("Leere Antworten lassen sich nicht übernehmen.")
        a.comment = ""
        a.later = False
        # A previously public answer requires a new disclosure decision.
        if "internal" not in (
            a.visibility or previous.questions[qid]["visibility"],
            q["visibility"],
        ):
            a.visibility = "review"
        else:
            a.visibility = "internal"
        validate_answer(lib, key, a, sites, objects)
        answers[key] = a
        if not q.get("activation") and qid not in fields.scope.include:
            fields.scope.include.append(qid)
        blocked.add(key)
        if context == "project" and q["scope"] == "site" and sites:
            blocked.update(s + ":" + qid for s in sites)
    for key in selection.photos:
        target = original["photos"][key]["target"]
        photos.check_target(target, lib, dict(sites=sites, objects=objects))
        if target.startswith("question:"):
            qid = target.split(":")[2]
            if not same_format(previous.questions[qid], lib.questions[qid]):
                raise ValueError("Foto gehört zu einer geänderten Frage.")
    return sites, objects, answers, blocked


def store(conn, project, selection, prepared):
    row = conn.execute(
        "SELECT revision FROM survey_projects WHERE id=?", (selection.source,)
    ).fetchone()
    if not row or row[0] != selection.revision:
        raise HTTPException(409, "Die Quelle hat sich geändert. Auswahl neu laden.")
    sites, objects, answers, blocked = prepared
    conn.executemany(
        "INSERT INTO survey_sites VALUES (?,?,?)", [(project, k, n) for k, n in sites.items()]
    )
    for key, o in objects.items():
        conn.execute(
            """INSERT INTO survey_objects
            (project,site,id,kind,name,rack,fibers,parent,quantity,details)
            VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                project,
                o["site"],
                key,
                o["kind"],
                o["name"],
                o["rack"],
                json.dumps(o["fibers"]),
                o["parent"],
                o["quantity"],
                json.dumps(o["details"]),
            ),
        )
    conn.executemany(
        "INSERT INTO survey_answers VALUES (?,?,?,?)",
        [(project, *k.split(":", 1), a.model_dump_json()) for k, a in answers.items()],
    )
    conn.execute(
        "UPDATE survey_projects SET blocked=? WHERE id=?", (json.dumps(sorted(blocked)), project)
    )
    for key in selection.photos:
        conn.execute(
            """INSERT INTO survey_photos
            SELECT ?,id,digest,target,caption,rotation,0,position FROM survey_photos
            WHERE project=? AND id=?""",
            (project, selection.source, key),
        )
