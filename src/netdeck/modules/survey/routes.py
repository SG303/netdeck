"""Revision-checked edits to assessments and their pinned definitions."""

import asyncio
import json
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import ValidationError

from netdeck.brand import defaults

from . import personal, photos, reports, reuse
from .inventory import Margins, Record, check_objects
from .library import bundled, pinned, remember
from .model import Answer, Changes, Create, Fields, initial, validate_answer
from .rules import Evaluation
from .validate import OBJECT_RELATIONS, SCOPE_RELATIONS, STATE_TESTS, TESTS

router = APIRouter(prefix="/api/m/survey")


def editable(data):
    if data["fields"]["status"] == "closed":
        raise HTTPException(409, "Aufnahme ist abgeschlossen. Zuerst wieder öffnen.")


def conflict():
    raise HTTPException(409, "Diese Aufnahme wurde in einem anderen Tab geändert.")


@router.put("/margins")
def save_margins(request: Request, margins: Margins):
    request.app.state.core.settings.set("survey.margins", margins.model_dump())
    return margins


@router.get("/library")
def catalog(request: Request) -> dict:
    db = request.app.state.core.db
    generation = db.generation
    issue = ""
    try:
        revision, definitions, _ = personal.saved(db, bundled())
    except HTTPException as exc:
        # Keep the editor accessible for genuine, incompatible customizations.
        revision, definitions = personal.current(db, bundled())
        issue = exc.detail
    photos.guard(db, generation)
    return dict(
        revision=revision,
        generation=generation,
        personal=definitions,
        issue=issue,
        standard=bundled().data,
        updates=personal.updates(db, bundled()),
        operators={k: sorted(v) for k, v in TESTS.items()},
        states=sorted(STATE_TESTS),
        relations={a + ":" + b: v for (a, b), v in (OBJECT_RELATIONS | SCOPE_RELATIONS).items()},
    )


@router.put("/library/seen")
def seen(request: Request, generation: int) -> dict:
    db = request.app.state.core.db
    with db.write() as conn:
        photos.guard(db, generation)
        personal.mark_seen(conn, bundled())
    return {"ok": True}


@router.get("/library/export")
def export_library(request: Request) -> dict:
    return personal.current(request.app.state.core.db, bundled())[1]


@router.put("/library")
def update_library(request: Request, draft: personal.Draft) -> dict:
    db = request.app.state.core.db
    definitions = draft.personal.model_dump(exclude_none=True)
    previous = personal.current(db, bundled())[1]
    personal.combine(bundled(), definitions, previous)
    with db.write() as conn:
        photos.guard(db, draft.generation)
        personal.write(conn, draft.revision, definitions, bundled())
    return dict(revision=draft.revision + 1)


@router.post("/library/preview")
def preview(request: Request, draft: personal.Preview) -> dict:
    db = request.app.state.core.db
    photos.guard(db, draft.generation)
    revision, previous = personal.current(db, bundled())
    if draft.revision != revision:
        conflict()
    library = personal.combine(bundled(), draft.personal.model_dump(exclude_none=True), previous)
    return personal.simulate(library, draft)


@router.get("/templates")
def templates(request: Request) -> list:
    _, _, lib = personal.saved(request.app.state.core.db, bundled())
    return lib.data["templates"]


@router.get("/projects")
def projects(request: Request) -> list:
    db = request.app.state.core.db
    generation = db.generation
    photos.guard(db, generation)
    rows = db.query(
        """SELECT id,revision,updated,json_extract(fields,'$.name') AS name,
        json_extract(fields,'$.customer') AS customer,json_extract(fields,'$.status') AS status,
        json_extract(fields,'$.appointment') AS appointment
        FROM survey_projects ORDER BY updated DESC"""
    )
    photos.guard(db, generation)
    return [dict(row, generation=generation) for row in rows]


@router.post("/projects", status_code=201)
def create(request: Request, data: reuse.Start) -> dict:
    db = request.app.state.core.db
    generation = db.generation
    revision, _, lib = personal.saved(db, bundled())
    try:
        fields = initial(Create(**data.model_dump(exclude={"reuse"})), lib)
        fields.plan.margins = Margins.model_validate(
            request.app.state.core.settings.get("survey.margins") or {}
        )
    except ValueError as exc:
        raise HTTPException(422, "Unbekannte Vorlage.") from exc
    if data.reuse:
        pick = data.reuse
        photos.guard(db, pick.generation)
        source_revision, previous, original, _ = read_project(db, pick.source)
        if source_revision != pick.revision:
            conflict()
        try:
            prepared = reuse.prepare(pick, previous, original, lib, fields)
        except KeyError as exc:
            raise HTTPException(422, "Auswahl enthält unbekannte Einträge.") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
    with db.write() as conn:
        photos.guard(db, generation)
        if conn.execute("SELECT revision FROM survey_personal").fetchone()[0] != revision:
            conflict()
        conn.execute(
            "INSERT OR IGNORE INTO survey_libraries VALUES (?,?)", (lib.digest, lib.content)
        )
        project = conn.execute(
            "INSERT INTO survey_projects(library,updated,fields) VALUES (?,?,?)",
            (lib.digest, datetime.now(UTC).isoformat(), fields.model_dump_json()),
        ).lastrowid
        if data.reuse:
            reuse.store(conn, project, data.reuse, prepared)
    remember(lib)
    return {"id": project}


def read_project(db, project):
    with db.read() as conn:
        conn.execute("BEGIN")
        row = conn.execute(
            """SELECT revision,fields,blocked,library FROM survey_projects WHERE id=?""",
            (project,),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Bestandesaufnahme nicht gefunden.")
        lib = pinned(conn, row["library"])
        sites = {
            v["id"]: v["name"]
            for v in conn.execute(
                "SELECT * FROM survey_sites WHERE project=? ORDER BY rowid", (project,)
            )
        }
        objects = {
            v["id"]: dict(
                site=v["site"],
                kind=v["kind"],
                name=v["name"],
                rack=v["rack"],
                fibers=json.loads(v["fibers"]),
                parent=v["parent"],
                quantity=v["quantity"],
                details=json.loads(v["details"]),
            )
            for v in conn.execute(
                "SELECT * FROM survey_objects WHERE project=? ORDER BY rowid", (project,)
            )
        }
        answers = {
            v["context"] + ":" + v["question"]: json.loads(v["answer"])
            for v in conn.execute("SELECT * FROM survey_answers WHERE project=?", (project,))
        }
        images = photos.read(conn, project)
        reviews = {
            v["id"]: dict(status=v["status"], reason=v["reason"])
            for v in conn.execute("SELECT * FROM survey_reviews WHERE project=?", (project,))
        }
        tasks = {
            v["id"]: dict(context=v["context"], question=v["question"], **json.loads(v["details"]))
            for v in conn.execute("SELECT * FROM survey_tasks WHERE project=?", (project,))
        }
    data = dict(
        fields=Fields.model_validate_json(row["fields"]).model_dump(mode="json"),
        sites=sites,
        objects=objects,
        answers=answers,
        reviews=reviews,
        photos=images,
        tasks=tasks,
    )
    return row["revision"], lib, data, set(json.loads(row["blocked"]))


@router.post("/projects/{project}/questions")
def add_question(request: Request, project: int, addition: personal.Addition) -> dict:
    db = request.app.state.core.db
    photos.guard(db, addition.generation)
    revision, lib, data, _ = read_project(db, project)
    editable(data)
    if revision != addition.revision:
        conflict()
    if data["fields"]["review_import"]:
        raise HTTPException(409, "Zuerst die Übernahme bestätigen.")
    if addition.question:
        q = addition.question.model_dump(exclude_none=True)
        if q["id"] in lib.questions or q.get("activation") or q["scope"] != "project":
            raise HTTPException(422, "Neue Projektfrage prüfen.")
        lib = personal.combine(lib, {"questions": [q]})
        fields = data["fields"]
        fields["scope"]["include"].append(q["id"])
        fields["position"] = dict(
            view=q["phase"], context="project", topic=q["topic"], question=q["id"]
        )
    else:
        q = lib.questions.get(addition.promote)
        if (
            not q
            or not q["id"].startswith("personal.questions.")
            or q["id"] not in data["fields"]["scope"]["include"]
        ):
            raise HTTPException(422, "Keine eigene Projektfrage.")
    if addition.publish or not addition.question:
        version, definitions = personal.current(db, bundled())
        questions = definitions.setdefault("questions", [])
        if any(v["id"] == q["id"] for v in questions):
            raise HTTPException(409, "Diese Frage ist bereits in der Bibliothek.")
        questions.append(q)
        personal.combine(bundled(), definitions)
    with db.write() as conn:
        photos.guard(db, addition.generation)
        row = conn.execute("SELECT revision FROM survey_projects WHERE id=?", (project,)).fetchone()
        if not row or row[0] != revision:
            conflict()
        if addition.publish or not addition.question:
            personal.write(conn, version, definitions, bundled())
        if addition.question:
            conn.execute(
                "INSERT OR IGNORE INTO survey_libraries VALUES (?,?)", (lib.digest, lib.content)
            )
            conn.execute(
                "UPDATE survey_projects SET library=?,fields=?,revision=revision+1,"
                "updated=? WHERE id=?",
                (lib.digest, json.dumps(fields), datetime.now(UTC).isoformat(), project),
            )
            conn.execute(
                "DELETE FROM survey_libraries WHERE digest NOT IN "
                "(SELECT library FROM survey_projects UNION SELECT library FROM survey_versions)"
            )
    if addition.question:
        remember(lib)
    return {"id": q["id"]}


@router.get("/projects/{project}")
def get(request: Request, project: int, edit: bool = False) -> dict:
    db = request.app.state.core.db
    generation = db.generation
    photos.guard(db, generation)
    revision, lib, data, blocked = read_project(db, project)
    if data["fields"]["status"] == "closed":
        frozen = load_version(db, project, 0)
        photos.guard(db, generation)
        return dict(
            revision=revision,
            generation=generation,
            library=lib.data,
            data=frozen["data"],
            evaluation=frozen["evaluation"],
            promotable=[],
        )
    evaluation = Evaluation(
        lib,
        Fields.model_validate(data["fields"]),
        data["sites"],
        {} if data["fields"]["review_import"] else data["objects"],
        {} if data["fields"]["review_import"] else data["answers"],
        blocked,
        data["reviews"],
    )
    result = dict(revision=revision, library=lib.data, data=data, evaluation=evaluation.result())
    if edit:
        result["generation"] = generation
        saved = {q["id"] for q in personal.current(db, bundled())[1].get("questions", [])}
        result["promotable"] = [
            key
            for key in data["fields"]["scope"]["include"]
            if key.startswith("personal.questions.")
            and key not in saved
            and lib.questions[key]["scope"] == "project"
        ]
    photos.guard(db, generation)
    return result


def check_advisor(lib, changes, entries, data):
    for key, review in changes.reviews.items():
        entry = entries.get(key)
        if not entry:
            raise ValueError("Der Auslöser ist nicht mehr aktuell.")
        if entry["type"] == "raise_finding":
            if review.status == "dismissed":
                raise ValueError("Ungültiger Bearbeitungsstand.")
            if (
                entry["severity"] == "conflict"
                and review.status == "accepted"
                and not review.reason.strip()
            ):
                raise ValueError("Zum Akzeptieren des Konflikts ist eine Begründung nötig.")
        elif review.status not in ("accepted", "dismissed", "open"):
            raise ValueError("Ungültige Auswahl.")
    for task_id, task in changes.tasks.items():
        if task is None:
            data["tasks"].pop(task_id, None)
            continue
        if task.question:
            validate_answer(
                lib, task.context + ":" + task.question, None, data["sites"], data["objects"]
            )
        elif task.context not in data["objects"]:
            raise ValueError("Die Pendenz braucht ein Objekt oder eine Frage.")
        previous = data["tasks"].get(task_id, {})
        if task.suggestion and previous.get("suggestion") != task.suggestion:
            entry = entries.get(task.suggestion)
            if (
                not entry
                or entry["type"] != "suggest_task"
                or not any(
                    task.context + ":" + task.question in r["inputs"] for r in entry["reasons"]
                )
            ):
                raise ValueError("Ungültiger Vorschlag.")
        data["tasks"][task_id] = task.model_dump(mode="json")
    linked = [t["suggestion"] for t in data["tasks"].values() if t["suggestion"]]
    if len(linked) != len(set(linked)):
        raise ValueError("Diese Pendenz ist bereits erfasst.")


def apply_answers(lib, changes, sites, objects, answers, blocked, previous_sites):
    """Keep a copied default pending independently of any site overrides."""
    current_sites = set(sites) or {"project"}
    inherited = {}
    for key in blocked:
        ctx, qid = key.split(":")
        source = "project:" + qid
        if (
            lib.questions[qid]["scope"] == "site"
            and source in answers
            and (ctx == "project" or ctx in previous_sites and key not in answers)
        ):
            inherited.setdefault(source, set()).add(key)
    for source, keys in inherited.items():
        qid = source.split(":")[1]
        keys.update(site + ":" + qid for site in current_sites - previous_sites)
        blocked.update(keys)

    before = answers.copy()
    for key, answer in changes.answers.items():
        ctx, _, qid = key.partition(":")
        if answer is not None or key not in answers:
            validate_answer(lib, key, answer, sites, objects)
        if ctx in objects and answer == Answer():
            changes.answers[key] = answer = None
        source = "project:" + qid
        previous = before.get(key, before.get(source, {}))
        if answer is None:
            answers.pop(key, None)
        else:
            answers[key] = answer.model_dump()
            if previous.get("value") == answer.value and previous.get("state") == answer.state:
                continue
        blocked.discard(key)
        for site_key in inherited.get(key, ()):
            if site_key not in changes.answers:
                blocked.discard(site_key)

    for key, answer in changes.answers.items():
        if answer is None and "project:" + key.split(":")[1] in blocked:
            blocked.add(key)
    if not set(changes.confirm) <= blocked | inherited.keys():
        raise ValueError("Diese Antwort benötigt keine Bestätigung.")
    for key in changes.confirm:
        blocked.discard(key)
        for site_key in inherited.get(key, ()):
            if site_key not in answers:
                blocked.discard(site_key)
    return set(changes.confirm)


@router.patch("/projects/{project}")
def patch(request: Request, project: int, changes: Changes) -> dict:
    db = request.app.state.core.db
    # Legacy patches can omit the generation only before the first restore.
    generation = changes.generation or 0
    photos.guard(db, changes.generation)
    revision, lib, data, blocked = read_project(db, project)
    editable(data)
    if revision != changes.revision:
        conflict()
    if data["fields"]["review_import"]:
        if changes.fields != {"review_import": False} or any(
            (
                changes.sites,
                changes.objects,
                changes.answers,
                changes.reviews,
                changes.tasks,
                changes.photos,
                changes.confirm,
            )
        ):
            raise HTTPException(409, "Zuerst die Übernahme bestätigen.")
    elif "review_import" in changes.fields:
        raise HTTPException(422, "Ungültige Änderung der Übernahme.")
    sites, objects, answers, reviews = (data[k] for k in ("sites", "objects", "answers", "reviews"))
    previous_sites = set(sites) or {"project"}
    # Check the full outcome before taking the writer lock. Only changed records are written.
    try:
        fields = Fields.model_validate(data["fields"] | changes.fields)
        if fields.status == "closed":
            raise ValueError("Bitte über die Abschlussprüfung abschliessen.")
        for key, item in changes.objects.items():
            if item is None:
                objects.pop(key, None)
                continue
            previous = objects.get(key)
            if previous and (previous["site"] != item.site or previous["kind"] != item.kind):
                raise ValueError("Standort und Objekttyp dürfen nicht wechseln.")
            objects[key] = item.model_dump()
            objects[key]["details"] = item.details.model_dump(
                exclude_defaults=True, exclude_none=True
            )
        for key, name in changes.sites.items():
            if name is None:
                sites.pop(key, None)
            else:
                sites[key] = name
        check_objects(sites, objects)
        removed = {
            k for group in (changes.objects, changes.sites) for k, v in group.items() if v is None
        }
        for key, photo in changes.photos.items():
            if key not in data["photos"]:
                raise ValueError("Foto nicht gefunden.")
            if photo:
                photos.check_target(photo.target, lib, data)
                data["photos"][key] = photo.model_dump()
            else:
                del data["photos"][key]
        pos = fields.position
        if (
            (
                pos.context not in ("project", "all")
                and pos.context not in sites
                and pos.context not in objects
            )
            or (pos.question and pos.question not in lib.questions)
            or (pos.topic and pos.topic not in lib.topics)
        ):
            raise ValueError("Ungültige Arbeitsposition.")
        confirmations = apply_answers(
            lib, changes, sites, objects, answers, blocked, previous_sites
        )
        reviews.update({k: v.model_dump() for k, v in changes.reviews.items()})
        evaluation = Evaluation(lib, fields, sites, objects, answers, blocked, reviews)
        result = evaluation.result()
        if not confirmations <= evaluation.active.keys() | {
            "project:" + row["id"] for row in result["shared"]
        }:
            raise ValueError("Inaktive Antworten lassen sich nicht bestätigen.")
        entries = {entry["id"]: entry for entry in result["entries"]}
        check_advisor(lib, changes, entries, data)
        if removed:
            for key, a in answers.items():
                ctx, qid = key.split(":")
                if ctx in removed or (
                    lib.questions[qid]["answer"]["type"] == "object_reference"
                    and a["value"] in removed
                ):
                    raise ValueError("Noch mit einer Antwort verknüpft.")
            if any(task["context"] in removed for task in data["tasks"].values()):
                raise ValueError("Noch mit einer Pendenz verknüpft.")
            for image in data["photos"].values():
                photos.check_target(image["target"], lib, data)
        stale = reviews.keys() - entries.keys()
        for key in stale:
            del reviews[key]
        retained = json.dumps(sorted(evaluation.retained()))
    except ValidationError as exc:
        raise HTTPException(422, "Projektangaben und Auswahl prüfen.") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    with db.write() as conn:
        photos.guard(db, generation)
        updated = conn.execute(
            """UPDATE survey_projects SET revision=revision+1,updated=?,fields=?,blocked=?
          WHERE id=? AND revision=? AND library=?""",
            (
                datetime.now(UTC).isoformat(),
                fields.model_dump_json(),
                retained,
                project,
                revision,
                lib.digest,
            ),
        )
        if not updated.rowcount:
            conflict()
        photos.update(conn, project, changes.photos)
        for key, name in changes.sites.items():
            if name is None:
                conn.execute("DELETE FROM survey_sites WHERE project=? AND id=?", (project, key))
                continue
            conn.execute(
                """INSERT INTO survey_sites VALUES (?,?,?)
               ON CONFLICT(project,id) DO UPDATE SET name=excluded.name""",
                (project, key, name),
            )
        for key, item in changes.objects.items():
            if item is None:
                conn.execute("DELETE FROM survey_objects WHERE project=? AND id=?", (project, key))
                continue
            conn.execute(
                """INSERT INTO survey_objects VALUES (?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(project,id) DO UPDATE SET name=excluded.name,
               rack=excluded.rack, fibers=excluded.fibers, parent=excluded.parent,
               quantity=excluded.quantity, details=excluded.details""",
                (
                    project,
                    item.site,
                    key,
                    item.kind,
                    item.name,
                    item.rack,
                    json.dumps(item.fibers),
                    item.parent,
                    item.quantity,
                    json.dumps(objects[key]["details"]),
                ),
            )
        for key, answer in changes.answers.items():
            params = (project, *key.split(":", 1))
            if answer is None:
                conn.execute(
                    """DELETE FROM survey_answers
                    WHERE project=? AND context=? AND question=?""",
                    params,
                )
            else:
                conn.execute(
                    """INSERT INTO survey_answers VALUES (?,?,?,?)
                    ON CONFLICT(project,context,question) DO UPDATE SET answer=excluded.answer""",
                    (*params, answer.model_dump_json()),
                )
        conn.executemany(
            "DELETE FROM survey_reviews WHERE project=? AND id=?", [(project, k) for k in stale]
        )
        for key, review in changes.reviews.items():
            conn.execute(
                """INSERT INTO survey_reviews VALUES (?,?,?,?)
                ON CONFLICT(project,id) DO UPDATE SET status=excluded.status,
                reason=excluded.reason""",
                (project, key, review.status, review.reason),
            )
        for key, task in changes.tasks.items():
            if task is None:
                conn.execute("DELETE FROM survey_tasks WHERE project=? AND id=?", (project, key))
                continue
            conn.execute(
                """INSERT INTO survey_tasks VALUES (?,?,?,?,?)
                ON CONFLICT(project,id) DO UPDATE SET context=excluded.context,
                question=excluded.question,details=excluded.details""",
                (
                    project,
                    key,
                    task.context,
                    task.question,
                    task.model_dump_json(exclude={"context", "question"}),
                ),
            )
    if any(item is None for item in changes.photos.values()):
        photos.collect(request.app.state.core)
    return dict(revision=revision + 1, evaluation=result, reviews=reviews)


@router.delete("/projects/{project}")
def delete(request: Request, project: int, revision: int, generation: int = 0) -> dict:
    db = request.app.state.core.db
    with db.write() as conn:
        photos.guard(db, generation)
        if not conn.execute(
            "DELETE FROM survey_projects WHERE id=? AND revision=?", (project, revision)
        ).rowcount:
            conflict()
        conn.execute(
            "DELETE FROM survey_libraries WHERE digest NOT IN "
            "(SELECT library FROM survey_projects UNION SELECT library FROM survey_versions)"
        )
    photos.collect(request.app.state.core)
    return {"deleted": True}


def import_image(core, project, raw):
    try:
        upload = photos.Upload.model_validate_json(raw)
        photos.guard(core.db, upload.generation)
        revision, lib, data, _ = read_project(core.db, project)
        editable(data)
        if revision != upload.revision:
            conflict()
        if data["fields"]["review_import"]:
            raise HTTPException(409, "Zuerst die Übernahme bestätigen.")
        photos.check_target(upload.target, lib, data)
    except ValueError as exc:
        raise HTTPException(422, "Bild oder Zuordnung prüfen.") from exc
    return photos.publish(core, project, upload)


@router.post("/projects/{project}/photos", status_code=201)
async def upload_photo(request: Request, project: int) -> dict:
    raw = bytearray()
    async for part in request.stream():
        if len(raw) + len(part) > photos.ENCODED_LIMIT + 2048:
            raise HTTPException(413, "Bild grösser als 20 MiB.")
        raw.extend(part)
    return await asyncio.to_thread(import_image, request.app.state.core, project, raw)


@router.get("/projects/{project}/photos/{photo}")
def get_photo(
    request: Request, project: int, photo: str, version: int = 0, generation: int | None = None
):
    core = request.app.state.core
    db = core.db
    current = db.generation if generation is None else generation
    photos.guard(db, current)
    if version:
        row = db.query_one(
            "SELECT digest FROM survey_version_photos WHERE project=? AND id=? AND number=?",
            (project, photo, version),
        )
    else:
        row = db.query_one(
            "SELECT digest FROM survey_photos WHERE project=? AND id=?", (project, photo)
        )
    if not row or len(row[0]) != 64 or set(row[0]) - set("0123456789abcdef"):
        raise HTTPException(404, "Foto nicht gefunden.")
    with db.file_swap:
        photos.guard(db, current)
        try:
            content = (core.cfg.files_dir / "survey" / (row[0] + ".jpg")).read_bytes()
        except FileNotFoundError as exc:
            raise HTTPException(404, "Bilddatei nicht gefunden.") from exc
    photos.guard(db, current)
    headers = {}
    if generation is not None:
        headers["Cache-Control"] = (
            "private, max-age=31536000, immutable" if version else "private, max-age=3600"
        )
    return Response(content, media_type="image/jpeg", headers=headers)


class Revision(Record):
    generation: int
    revision: int


class Completion(Revision):
    acknowledge: bool = False


class ReportRequest(Revision):
    version: int = 0


def load_version(db, project, number):
    row = db.query_one(
        """SELECT snapshot FROM survey_versions
        WHERE project=? AND (?=0 OR number=?) ORDER BY number DESC LIMIT 1""",
        (project, number, number),
    )
    if not row:
        raise HTTPException(404, "Abschluss nicht gefunden.")
    return json.loads(row[0])


def versions(db, project):
    return [
        dict(r)
        for r in db.query(
            "SELECT number,completed FROM survey_versions WHERE project=? ORDER BY number DESC",
            (project,),
        )
    ]


def check_revision(db, project, body):
    photos.guard(db, body.generation)
    row = db.query_one(
        "SELECT revision,json_extract(fields,'$.status') FROM survey_projects WHERE id=?",
        (project,),
    )
    if not row or row[0] != body.revision:
        conflict()
    return row[1] == "closed"


def prepare_report(core, project, body, stamp):
    revision, lib, data, blocked = read_project(core.db, project)
    if revision != body.revision:
        conflict()
    editable(data)
    if data["fields"]["review_import"]:
        raise HTTPException(409, "Zuerst die Übernahme bestätigen.")
    engine = Evaluation(
        lib,
        Fields.model_validate(data["fields"]),
        data["sites"],
        data["objects"],
        data["answers"],
        blocked,
        data["reviews"],
    )
    ev = engine.result()
    report = reports.build(engine, data, ev, defaults(core.settings).model_dump(), stamp)
    return dict(data=data, evaluation=ev, report=report)


def report_for(core, project, body):
    db = core.db
    closed = check_revision(db, project, body)
    if body.version or closed:
        report = load_version(db, project, body.version)["report"]
    else:
        report = prepare_report(core, project, body, "Arbeitsstand")["report"]
    check_revision(db, project, body)
    return report


@router.post("/projects/{project}/report")
def report_view(request: Request, project: int, body: ReportRequest) -> dict:
    core = request.app.state.core
    items = versions(core.db, project)
    report = report_for(core, project, body)
    return dict(versions=items, **{k: report[k] for k in ("review", "public", "photos", "brand")})


@router.post("/projects/{project}/excel/{variant}")
def excel(
    request: Request,
    project: int,
    variant: Literal["customer", "internal", "requests"],
    body: ReportRequest,
):
    report = report_for(request.app.state.core, project, body)
    name = {
        "customer": "Bestandesaufnahme",
        "internal": "Bestandesaufnahme-intern",
        "requests": "Kundenanfragen",
    }[variant]
    return Response(
        reports.workbook(report, variant),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'},
    )


def change_status(conn, project, revision, status, now):
    row = conn.execute(
        """UPDATE survey_projects SET revision=revision+1,updated=?,
       fields=json_set(fields,'$.status',?) WHERE id=? AND revision=? RETURNING library""",
        (now, status, project, revision),
    ).fetchone()
    if not row:
        conflict()
    return row[0]


@router.post("/projects/{project}/complete")
def complete(request: Request, project: int, body: Completion) -> dict:
    core = request.app.state.core
    db = core.db
    check_revision(db, project, body)
    now = datetime.now(UTC)
    number = len(versions(db, project)) + 1
    snapshot = prepare_report(
        core, project, body, f"Version {number} · {now.astimezone():%d.%m.%Y}"
    )
    if snapshot["report"]["review"]["groups"] and not body.acknowledge:
        raise HTTPException(422, "Offene Punkte vor dem Abschluss ausdrücklich bestätigen.")
    snapshot["data"]["fields"]["status"] = "closed"
    content = json.dumps(snapshot, ensure_ascii=False)
    with db.write() as conn:
        photos.guard(db, body.generation)
        digest = change_status(conn, project, body.revision, "closed", now.isoformat())
        conn.execute(
            "INSERT INTO survey_versions VALUES (?,?,?,?,?)",
            (project, number, now.isoformat(), digest, content),
        )
        conn.execute(
            """INSERT INTO survey_version_photos
            SELECT project,?,id,digest FROM survey_photos WHERE project=?""",
            (number, project),
        )
    return dict(number=number, revision=body.revision + 1)


@router.post("/projects/{project}/reopen")
def reopen(request: Request, project: int, body: Revision) -> dict:
    db = request.app.state.core.db
    if not check_revision(db, project, body):
        raise HTTPException(409, "Die Aufnahme ist bereits in Bearbeitung.")
    with db.write() as conn:
        photos.guard(db, body.generation)
        change_status(conn, project, body.revision, "active", datetime.now(UTC).isoformat())
    return dict(revision=body.revision + 1)
