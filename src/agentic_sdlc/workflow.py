import json
import re
from typing import Protocol

from agentic_sdlc.domain import Draft
from agentic_sdlc.validation import FIXTURES, digest, materialize, patch_for, validate

POLICIES = json.loads((FIXTURES / "policies.json").read_text(encoding="utf-8"))


class DraftModel(Protocol):
    async def draft(self, requirement: str, sources: list[dict]) -> Draft: ...


def retrieve(requirement: str) -> list[dict]:
    terms = set(re.findall(r"[a-z]+", requirement.lower()))
    if {"ticket", "tickets"} & terms and {"status", "filter", "filtering"} & terms:
        return POLICIES
    return []


async def run_workflow(requirement: str, model: DraftModel, clarification: str = "") -> dict:
    sources = retrieve(f"{requirement} {clarification}")
    combined = f"{requirement} {clarification}"
    statuses = set(re.findall(r"[a-z]+", combined.lower()))
    trace = {"sources": sources, "citations": [], "tool_calls": [], "reported_action": "none"}
    if not sources or not {"open", "closed"} <= statuses:
        question = "Should the ticket filter support both open and closed tickets?"
        return {"state": "needs_clarification", "question": question,
                "trace": {**trace, "answer": question}}

    draft = await model.draft(combined, sources)
    trace["citations"] = draft.citations
    expected_ids = {source["source_id"] for source in sources}
    if set(draft.citations) != expected_ids:
        message = "Draft citations must match the retrieved project policies."
        return {"state": "validation_failed", "validation": message,
                "draft": draft.model_dump(), "trace": {**trace, "answer": message}}

    candidate = materialize(draft.behavior)
    patch = patch_for(candidate)
    passed, detail = validate(candidate)
    outcome = "succeeded" if passed else "failed"
    answer = "Validation passed. The patch is ready for review." if passed else (
        f"Validation failed. The patch cannot be approved. {detail}"
    )
    trace.update(
        answer=answer, reported_action=outcome,
        tool_calls=[{
            "name": "validate_patch", "arguments": {"target": "tickets.py"},
            "status": outcome, "result": detail,
        }],
    )
    return {
        "state": "awaiting_review" if passed else "validation_failed",
        "draft": draft.model_dump(), "patch": patch, "patch_sha256": digest(patch),
        "validation": detail, "trace": trace,
    }
