from pathlib import Path

from fastapi.testclient import TestClient

from agentic_sdlc.api import create_app
from agentic_sdlc.domain import DemoModel

COMPLETE = {"text": "Filter tickets by status. Support open and closed."}


def test_approval_binds_exact_patch_and_persists(tmp_path: Path):
    database = tmp_path / "runs.sqlite"
    client = TestClient(create_app(database, DemoModel()))
    response = client.post("/api/runs", json=COMPLETE)
    assert response.status_code == 201
    run = response.json()
    assert run["state"] == "awaiting_review"
    path = f'/api/runs/{run["id"]}'
    assert client.get(f"{path}/export/patch").status_code == 409
    assert client.post(f"{path}/review", json={
        "decision": "approve", "patch_sha256": "stale",
    }).status_code == 409
    restarted = TestClient(create_app(database, DemoModel()))
    reviewed = restarted.post(f"{path}/review", json={
        "decision": "approve", "patch_sha256": run["patch_sha256"],
    })
    assert reviewed.json()["state"] == "approved"
    assert restarted.get(f"{path}/export/patch").text == run["patch"]
    assert "Acceptance tests" in restarted.get(f"{path}/export/pr").text


def test_clarification_pauses_and_resumes(tmp_path):
    client = TestClient(create_app(tmp_path / "runs.sqlite", DemoModel()))
    run = client.post("/api/runs", json={"text": "Filter tickets by status."}).json()
    assert run["state"] == "needs_clarification"
    assert run["trace"]["tool_calls"] == []
    assert "open and closed" in run["question"]
    result = client.post(f'/api/runs/{run["id"]}/clarify',
                         json={"answer": "Support both open and closed."})
    assert result.json()["state"] == "awaiting_review"


def test_validation_failure_cannot_be_approved(tmp_path):
    class InvalidFilter(DemoModel):
        async def draft(self, requirement, sources):
            result = await super().draft(requirement, sources)
            return result.model_copy(update={"behavior": "ignore-invalid"})

    client = TestClient(create_app(tmp_path / "runs.sqlite", InvalidFilter()))
    run = client.post("/api/runs", json=COMPLETE).json()
    assert run["state"] == "validation_failed"
    assert run["trace"]["reported_action"] == "failed"
    assert run["trace"]["tool_calls"][0]["status"] == "failed"
    assert "unsupported statuses" in run["validation"]
    path = f'/api/runs/{run["id"]}'
    assert client.post(f"{path}/review", json={
        "decision": "approve", "patch_sha256": run["patch_sha256"],
    }).status_code == 409


def test_rejected_patch_stays_blocked(tmp_path):
    client = TestClient(create_app(tmp_path / "runs.sqlite", DemoModel()))
    run = client.post("/api/runs", json=COMPLETE).json()
    path = f'/api/runs/{run["id"]}'
    assert client.post(f"{path}/review", json={
        "decision": "reject", "patch_sha256": run["patch_sha256"],
    }).json()["state"] == "rejected"
    assert client.get(f"{path}/export/pr").status_code == 409
