import difflib
import hashlib
from importlib.resources import files
import subprocess
import sys
import tempfile
from pathlib import Path

from agentic_sdlc.domain import Behavior

FIXTURES = files("agentic_sdlc") / "fixtures"
ORIGINAL = (FIXTURES / "tickets.txt").read_text(encoding="utf-8")
SUPPORTED = '    if status not in {"open", "closed"}:\n'
RETURN_ALL = "        return list(TICKETS)\n"

# A closed set of implementations. Model output selects an option and is
# never interpolated into Python source or subprocess arguments.
CONTRACT_TEST = """import sys

def prohibit_network(event, args):
    if event.startswith("socket."):
        raise RuntimeError("Network disabled")

sys.addaudithook(prohibit_network)
with open("tickets.py", encoding="utf-8") as source:
    compile(source.read(), "tickets.py", "exec")
from tickets import list_tickets

assert [t["id"] for t in list_tickets()] == ["T-100", "T-101", "T-102"]
assert [t["id"] for t in list_tickets("open")] == ["T-100", "T-102"]
assert [t["id"] for t in list_tickets("closed")] == ["T-101"]
try:
    list_tickets("unknown")
except ValueError:
    pass
else:
    raise AssertionError("unsupported statuses must raise ValueError")
print("Ticket contract passed.")
"""


def materialize(behavior: Behavior) -> str:
    invalid = (
        '        raise ValueError("Unsupported status")\n' if behavior == "strict" else RETURN_ALL
    )
    prefix = ORIGINAL.split("def list_tickets(", 1)[0]
    return (
        prefix + "def list_tickets(status=None):\n"
        "    if status is None:\n" + RETURN_ALL + SUPPORTED + invalid
        + '    return [ticket for ticket in TICKETS if ticket["status"] == status]\n'
    )


def patch_for(candidate: str) -> str:
    return "".join(difflib.unified_diff(
        ORIGINAL.splitlines(keepends=True), candidate.splitlines(keepends=True),
        fromfile="a/tickets.py", tofile="b/tickets.py",
    ))


def digest(patch: str) -> str:
    return hashlib.sha256(patch.encode()).hexdigest()


def validate(candidate: str) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory(prefix="sdlc-demo-") as directory:
        root = Path(directory)
        (root / "tickets.py").write_text(candidate, encoding="utf-8")
        (root / "check.py").write_text(CONTRACT_TEST, encoding="utf-8")
        try:
            result = subprocess.run(
                [sys.executable, "-I", "-B", "-c",
                 "import sys; sys.path.insert(0, '.'); exec(open('check.py').read())"],
                cwd=root, env={"PYTHONIOENCODING": "utf-8"}, capture_output=True,
                text=True, timeout=5, check=False,
            )
        except (subprocess.TimeoutExpired, OSError) as error:
            return False, f"Validation could not finish: {type(error).__name__}."
        if result.returncode:
            detail = result.stderr.strip().splitlines()
            return False, detail[-1] if detail else f"Validator exited with {result.returncode}."
        return True, result.stdout.strip()
