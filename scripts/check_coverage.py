"""Fail if backend coverage is below the targets. Run after `pytest --cov=app` (see .github/workflows/tests.yml).

Targets: at least 85% for each area below, at least 75% overall. Numbers come from coverage.py, never typed in.
Run from the backend folder:  uv run python ../scripts/check_coverage.py
"""

import subprocess
import sys

# (name, files coverage.py should include, minimum percent)
AREAS = [
    ("checks (validators, scheduler, geometry)", "app/checks/*", 85),
    ("game data", "app/game_data.py", 85),
    ("memory", "app/memory.py", 85),
    ("model gateway (llm)", "app/llm.py", 85),
    ("council routing (graphs)", "app/council/*", 85),
    ("overall", "app/*", 75),
]


def percent(include: str) -> float:
    out = subprocess.run(
        [sys.executable, "-m", "coverage", "report", f"--include={include}", "--format=total"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    ).stdout.strip()
    return float(out)


failed = False
for name, include, minimum in AREAS:
    got = percent(include)
    ok = got >= minimum
    failed |= not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}: {got:.1f}% (needs {minimum}%)")
sys.exit(1 if failed else 0)
