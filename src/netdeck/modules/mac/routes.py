"""Quick comparisons are stateless. Saved plans use optimistic revisions."""

import json

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from netdeck.brand import brand, save_brand

from .compare import Plan, evaluate
from .parse import Source, preview

router = APIRouter(prefix="/api/m/mac")


@router.post("/preview")
def inspect(source: Source, peers: list[Source]) -> dict:
    return preview(source, peers)


# Keep the original endpoints for previously loaded clients.
router.get("/brand")(brand)
router.put("/brand")(save_brand)


def checked(plan: Plan):
    try:
        return evaluate(plan)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/compare")
def compare(plan: Plan) -> dict:
    return checked(plan)


@router.get("/plans")
def plans(request: Request) -> list:
    return [
        dict(r)
        for r in request.app.state.core.db.query(
            "SELECT id,name,customer,day,status FROM mac_plans ORDER BY id DESC"
        )
    ]


def get_plan(request: Request, id: int):
    row = request.app.state.core.db.query_one("SELECT * FROM mac_plans WHERE id=?", (id,))
    if not row:
        raise HTTPException(404, "Migration nicht gefunden.")
    plan = Plan.model_validate_json(row["data"])
    return plan, row


@router.get("/plans/{id}")
def load(request: Request, id: int) -> dict:
    plan, row = get_plan(request, id)
    return dict(
        id=id,
        revision=row["revision"],
        status=row["status"],
        plan=plan,
        report=json.loads(row["frozen"]) if row["frozen"] else checked(plan),
    )


@router.post("/plans")
def create(request: Request, plan: Plan) -> dict:
    report = checked(plan)
    status = "active" if plan.active else "prep"
    data = plan.model_dump_json()
    with request.app.state.core.db.write() as conn:
        id = conn.execute(
            "INSERT INTO mac_plans(name,customer,day,status,data) VALUES (?,?,?,?,?)",
            (plan.name, plan.customer, plan.day.isoformat(), status, data),
        ).lastrowid
    return dict(id=id, revision=1, status=status, plan=plan, report=report)


@router.put("/plans/{id}")
def save(
    request: Request, id: int, revision: int, plan: Plan, close: bool = False, confirm: bool = False
) -> dict:
    previous, row = get_plan(request, id)
    if row["status"] == "closed":
        raise HTTPException(409, "Migration zuerst wieder öffnen.")

    # Existing measurements are append-only, including their source and filters.
    # Only the discarded flag may change.
    def kept(captures):
        return [c.model_copy(update={"discarded": False}) for c in captures]

    current = {(s.name, s.after): s for s in plan.switches}
    for old in previous.switches:
        if old.captures:
            sw = current.get((old.name, old.after))
            if not sw or kept(sw.captures[: len(old.captures)]) != kept(old.captures):
                raise HTTPException(
                    409, "Gespeicherte Erfassungen dürfen nicht überschrieben werden."
                )
    report = checked(plan)
    if close and (report["unresolved"] or report["warnings"]) and not confirm:
        raise HTTPException(409, "Abschluss mit offenen Punkten bestätigen.")
    status = "closed" if close else "active" if plan.active else "prep"
    frozen = json.dumps(report, ensure_ascii=False) if close else None
    data = plan.model_dump_json()
    with request.app.state.core.db.write() as conn:
        changed = conn.execute(
            """UPDATE mac_plans SET name=?,customer=?,day=?,status=?,data=?,frozen=?,
               revision=revision+1 WHERE id=? AND revision=? AND status!='closed'""",
            (plan.name, plan.customer, plan.day.isoformat(), status, data, frozen, id, revision),
        )
        if not changed.rowcount:
            raise HTTPException(409, "Migration wurde geändert. Bitte neu laden.")
    return dict(id=id, revision=revision + 1, status=status, plan=plan, report=report)


@router.post("/plans/{id}/reopen")
def reopen(request: Request, id: int, revision: int) -> dict:
    with request.app.state.core.db.write() as conn:
        changed = conn.execute(
            """UPDATE mac_plans SET frozen=NULL,revision=revision+1,
               status=CASE WHEN json_array_length(data,'$.active')>0 THEN 'active' ELSE 'prep' END
               WHERE id=? AND revision=? AND status='closed'""",
            (id, revision),
        )
        if not changed.rowcount:
            raise HTTPException(409, "Migration wurde geändert. Bitte neu laden.")
    return load(request, id)


@router.post("/export")
def export(
    request: Request,
    plan: Plan,
    print_view: bool = False,
    appendix: bool = True,
    id: int | None = None,
    revision: int | None = None,
):
    from .export import sections, workbook  # loads openpyxl

    if id is not None:
        saved = load(request, id)
        if saved["revision"] != revision:
            raise HTTPException(409, "Migration wurde geändert. Bitte neu laden.")
        plan, report = saved["plan"], saved["report"]
    else:
        report = checked(plan)
    if print_view:
        return JSONResponse(sections(plan, report, appendix))
    return Response(
        workbook(plan, report),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="netdeck-mac.xlsx"'},
    )
