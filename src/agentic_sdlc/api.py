import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StringConstraints
from typing import Annotated

from agentic_sdlc.domain import ADKModel, DemoModel
from agentic_sdlc.validation import digest
from agentic_sdlc.workflow import DraftModel, run_workflow

InputText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class Requirement(BaseModel):
    text: InputText


class Clarification(BaseModel):
    answer: InputText


class Review(BaseModel):
    decision: Literal["approve", "reject"]
    patch_sha256: str


def create_app(database: Path, model: DraftModel) -> FastAPI:
    database.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect():
        db = sqlite3.connect(database)
        try:
            with db:
                yield db
        finally:
            db.close()

    with connect() as db:
        db.execute("CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, revision INTEGER, payload TEXT)")

    def read(run_id: str) -> tuple[int, dict]:
        with connect() as db:
            row = db.execute("SELECT revision, payload FROM runs WHERE id = ?", (run_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Run not found.")
        return row[0], json.loads(row[1])

    def update(run_id: str, revision: int, run: dict) -> dict:
        with connect() as db:
            cursor = db.execute(
                "UPDATE runs SET revision = revision + 1, payload = ? WHERE id = ? AND revision = ?",
                (json.dumps(run), run_id, revision),
            )
            if cursor.rowcount != 1:
                raise HTTPException(409, "Run changed. Refresh before continuing.")
        return run

    async def evaluate(requirement: str, clarification: str = "") -> dict:
        try:
            return await run_workflow(requirement, model, clarification)
        except Exception as exc:
            # Do not expose provider exceptions or credentials to the client.
            raise HTTPException(502, "The draft could not be generated.") from exc

    app = FastAPI(title="Agentic SDLC Platform")

    @app.post("/api/runs", status_code=201)
    async def create(body: Requirement):
        run = {"id": uuid4().hex, "requirement": body.text, "clarification": "",
               **await evaluate(body.text)}
        with connect() as db:
            db.execute("INSERT INTO runs VALUES (?, 0, ?)", (run["id"], json.dumps(run)))
        return run

    @app.get("/api/runs/{run_id}")
    def load(run_id: str):
        return read(run_id)[1]

    @app.post("/api/runs/{run_id}/clarify")
    async def clarify(run_id: str, body: Clarification):
        revision, run = read(run_id)
        if run["state"] != "needs_clarification":
            raise HTTPException(409, "This run is not waiting for clarification.")
        clarification = f'{run["clarification"]} {body.answer}'.strip()
        if len(clarification) > 4000:
            raise HTTPException(422, "Clarifications are too long. Start a new run.")
        result = await evaluate(run["requirement"], clarification)
        return update(run_id, revision, {**run, "clarification": clarification, **result})

    @app.post("/api/runs/{run_id}/review")
    def review(run_id: str, body: Review):
        revision, run = read(run_id)
        if run["state"] != "awaiting_review" or digest(run["patch"]) != body.patch_sha256:
            raise HTTPException(409, "This exact patch is not awaiting review.")
        run["state"] = "approved" if body.decision == "approve" else "rejected"
        run["reviewed_sha256"] = body.patch_sha256
        return update(run_id, revision, run)

    @app.get("/api/runs/{run_id}/export/{artifact}", response_class=PlainTextResponse)
    def export(run_id: str, artifact: Literal["patch", "pr"]):
        _, run = read(run_id)
        if run["state"] != "approved" or digest(run["patch"]) != run["reviewed_sha256"]:
            raise HTTPException(409, "Approve this exact patch before exporting.")
        if artifact == "patch":
            return PlainTextResponse(run["patch"], headers={
                "Content-Disposition": 'attachment; filename="tickets.patch"'
            })
        draft = run["draft"]
        tests = "\n".join(f"- {item}" for item in draft["acceptance_tests"])
        return PlainTextResponse(
            f"# Add ticket status filtering\n\n{draft['story']}\n\n"
            f"## Acceptance tests\n\n{tests}\n\n"
            f"## Validation\n\n{run['validation']}\n\nReviewed patch: {run['reviewed_sha256']}\n",
            headers={"Content-Disposition": 'attachment; filename="pull-request.md"'},
        )

    frontend = Path("frontend/dist")
    if frontend.is_dir():
        app.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")
    return app


def app_factory() -> FastAPI:
    model_name = os.environ.get("SDLC_ADK_MODEL")
    return create_app(
        Path(os.environ.get("SDLC_DB", "runs.sqlite")),
        ADKModel(model_name) if model_name else DemoModel(),
    )
