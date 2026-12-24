"""Site assessment tools for AI agents, read only (see netdeck/agent.py)."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from netdeck.agent import Tools

from .reports import effective, label, value_text

API = "/api/m/survey"


def register(tools: Tools) -> None:
    api = tools.api

    @tools.read
    async def survey_projects() -> dict:
        """List the site assessments (Bestandesaufnahmen). They are read only here."""
        projects = await api("GET", f"{API}/projects")
        for project in projects:
            del project["generation"]
        return {"projects": projects}

    @tools.read
    async def survey_project(project_id: int) -> dict:
        """Read an assessment: project fields, sites, objects, findings, tasks, photos, progress.

        Read the questions with survey_answers and capacity results with survey_report.
        """
        saved = await api("GET", f"{API}/projects/{project_id}")
        data, evaluation = saved["data"], saved["evaluation"]
        findings = [
            {
                "where": label(data, e["context"]),
                "message": e["message"],
                "severity": e["severity"],
                "next": e.get("next", ""),
                **data["reviews"].get(e["id"], {"status": "open"}),
            }
            for e in evaluation["entries"]
            if e["type"] == "raise_finding"
        ]
        return {
            "fields": {k: v for k, v in data["fields"].items() if k not in ("scope", "position")},
            "progress": {k: evaluation[k] for k in ("total", "done", "required", "later")},
            "sites": data["sites"],
            "objects": data["objects"],
            "findings": findings,
            "tasks": [t | {"where": label(data, t["context"])} for t in data["tasks"].values()],
            "photos": data["photos"],
        }

    @tools.read
    async def survey_answers(
        project_id: int,
        state: Annotated[
            Literal["done", "open", "all"], Field(description="open = still to be answered")
        ] = "done",
        search: Annotated[str, Field(description="Part of topic, question, answer or place")] = "",
        offset: Annotated[int, Field(ge=0)] = 0,
        limit: Annotated[int, Field(ge=1, le=500)] = 200,
    ) -> dict:
        """Read the questions of an assessment with their answers and internal comments."""
        saved = await api("GET", f"{API}/projects/{project_id}")
        data, library = saved["data"], saved["library"]
        questions = {q["id"]: q for q in library["questions"]}
        topics = {t["id"]: t["title"] for t in library["topics"]}
        rows = []
        for row in saved["evaluation"]["rows"]:
            if state != "all" and row["done"] != (state == "done"):
                continue
            question = questions[row["id"]]
            answer = effective(data, row)
            item = {
                "topic": topics[question["topic"]],
                "where": label(data, row["context"]),
                "question": question["title"],
                "answer": value_text(data, question, answer),
                "comment": answer.get("comment", ""),
                "required": row["required"],
                "to_confirm": row["pending"],
            }
            text = " ".join(str(v) for v in item.values()).casefold()
            if search.strip().casefold() in text:
                rows.append({k: v for k, v in item.items() if v not in ("", False)})
        return {"total": len(rows), "rows": rows[offset : offset + limit]}

    @tools.read
    async def survey_report(project_id: int) -> dict:
        """Read the review and the customer report: requirements, inventory, capacity, requests."""
        saved = await api("GET", f"{API}/projects/{project_id}", edit=True)
        body = {k: saved[k] for k in ("generation", "revision")}
        report = await api("POST", f"{API}/projects/{project_id}/report", body)
        return {k: report[k] for k in ("versions", "review", "public")}

    @tools.read
    async def survey_photo(
        project_id: int, photo_id: Annotated[str, Field(description="Key in `photos`")]
    ):
        """Show a photo of an assessment."""
        return await tools.image(f"{API}/projects/{project_id}/photos/{photo_id}")
