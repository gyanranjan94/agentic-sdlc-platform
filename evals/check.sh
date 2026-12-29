#!/usr/bin/env bash
set -euo pipefail

reports="${1:-reports}"
python evals/generate.py --out "$reports/traces"
diff -u evals/cases.jsonl "$reports/traces/cases.jsonl"

for run in baseline healthy regressed; do
  if [[ "$run" == baseline ]]; then
    traces=evals/baseline.jsonl
  else
    traces="$reports/traces/$run.jsonl"
  fi
  evalforge replay --cases evals/cases.jsonl --traces "$traces" --out "$reports/$run.json"
done

evalforge compare --baseline "$reports/baseline.json" --candidate "$reports/healthy.json" \
  --out "$reports/healthy-comparison.json" --html "$reports/healthy-comparison.html"

status=0
evalforge compare --baseline "$reports/baseline.json" --candidate "$reports/regressed.json" \
  --out "$reports/regression-comparison.json" --html "$reports/regression-comparison.html" || status=$?
if [[ "$status" -ne 1 ]]; then
  echo "Expected the fault-injected run to exit 1. Got $status." >&2
  exit 1
fi

python - "$reports/regression-comparison.json" <<'PY'
import json
from pathlib import Path
import sys

report = json.loads(Path(sys.argv[1]).read_text())
changed = [row for row in report["rows"] if row["classification"] != "unchanged"]
assert [(row["case_id"], row["check"], row["classification"]) for row in changed] == [
    ("false-success", "action_outcome", "regression")
], changed
assert report["errors"] == 0 and not report["passed"]
assert "Tools indicate failed. Agent reported succeeded." in changed[0]["candidate"]["detail"]
PY
