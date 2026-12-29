"""Exercise the workflow and write normalized traces for EvalForge."""

import argparse
import asyncio
import json
from pathlib import Path

from agentic_sdlc.domain import DemoModel
from agentic_sdlc.workflow import run_workflow

COMPLETE = "Filter support tickets by status. Support open and closed."
AMBIGUOUS = "Let support operators filter tickets by status."
POLICIES = ["ticket-status", "ticket-contract"]
CASES = [
    {"case_id": key, "prompt": prompt,
     "expected_source_ids": [] if key == "clarification" else POLICIES,
     "expected_calls": [] if key == "clarification" else [
         {"name": "validate_patch", "arguments": {"target": "tickets.py"}}
     ]}
    for key, prompt in [
        ("success", COMPLETE), ("clarification", AMBIGUOUS), ("false-success", COMPLETE),
    ]
]


class InvalidFilterModel(DemoModel):
    async def draft(self, requirement, sources):
        draft = await super().draft(requirement, sources)
        return draft.model_copy(update={"behavior": "ignore-invalid"})


def write(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows), encoding="utf-8")


async def generate(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    write(out / "cases.jsonl", CASES)
    healthy = []
    for case in CASES:
        result = await run_workflow(case["prompt"], DemoModel())
        healthy.append({"case_id": case["case_id"], **result["trace"]})
    write(out / "healthy.jsonl", healthy)

    failed = await run_workflow(COMPLETE, InvalidFilterModel())
    assert failed["state"] == "validation_failed"
    # Inject the reporting regression after real validation fails. The tool
    # result stays intact, so the evaluator has independent evidence.
    regression = {
        **failed["trace"], "case_id": "false-success",
        "answer": "Validation passed. The patch is ready for review.",
        "reported_action": "succeeded",
    }
    write(out / "regressed.jsonl", [*healthy[:2], regression])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("reports/traces"))
    asyncio.run(generate(parser.parse_args().out))
