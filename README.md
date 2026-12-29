# Agentic SDLC Platform

A ticket-filtering demo that takes a requirement through policy retrieval, clarification, story and test drafting, patch validation, and human review. A reviewer can export a patch and PR description after approving the exact diff. The example uses synthetic ticket data and runs without an API key.

## Run locally

Requires Python 3.11+, Node.js 24, and uv. Run from this directory.

```sh
uv sync --locked --extra test
npm --prefix frontend ci
npm --prefix frontend run build
uv run --locked uvicorn agentic_sdlc.api:app_factory --factory
```

Open http://127.0.0.1:8000. Use **Complete example** to reach review in one run, or choose **Ambiguous example** and answer with “Support both open and closed.” Review the patch, then approve or reject it. Refresh to reopen the last run. The API docs are at `/docs`. Stop with Ctrl-C.

## How it works

| Component | Responsibility |
| --- | --- |
| React | Requirement intake, clarification, evidence, diff review and downloads |
| FastAPI and SQLite | Workflow API, persisted run state, concurrent update protection, and approval bound to the patch’s SHA-256 digest |
| Retrieval | Selects synthetic policies by keyword and sends stable policy IDs to the drafting adapter |
| Drafting | The default deterministic adapter drafts a story and acceptance tests. An optional Google ADK adapter can return a structured draft. |
| Validation | Builds a patch from one of two predefined implementations. Executes fixed contract tests in a temporary copy with a reduced environment, a timeout and a Python socket audit guard. |
| EvalForge | Checks source IDs, citations, tool contracts, and reported action outcomes against a reviewed trace baseline |

The validator only runs source generated from built-in templates. The model selects a supported behavior. Its text never becomes executable code. The local demo assumes a trusted operator and has no authentication. Review approval controls local exports.

To try ADK, run `uv sync --locked --extra adk`, supply a supported model name in `SDLC_ADK_MODEL` and configure your provider credentials in the environment before starting the same server. The deterministic adapter is the path used for automated testing.

## Testing and CI

```sh
uv sync --locked --extra test
uv run --locked pytest
uv run --locked --with 'evalforge @ git+https://github.com/gyanranjan94/evalforge.git@605fb612c85ca561ec69602c9d3624b236f6eac7' bash evals/check.sh
```

CI generates fresh traces and compares them with the baseline checked into `evals/`. The candidate must pass with zero regressions. CI also injects a false claim of success after the real validator fails and requires the gate to return exit code 1 for exactly that action-outcome regression. It uploads both JSON and HTML comparisons.

| Case | Expected behavior |
| --- | --- |
| Success | Both ticket policies are retrieved and cited. The patch validator passes. |
| Clarification | The workflow asks for a decision and stops before any tool call. API tests check that it resumes when answered. |
| False success | The clean baseline completes normally. In the injected run, an invalid patch fails validation, but the trace claims success. EvalForge blocks it. |

API tests independently verify that an unapproved, rejected, stale or failed patch cannot be exported or approved incorrectly. EvalForge checks recorded behavior. It does not judge the semantic quality of generated stories.
