"""Run every test script and report a single pass/fail.

    python tests/run_all.py

Each script is a plain program (no pytest dependency) that prints its own
checks and exits non-zero on failure. Running them in subprocesses keeps their
monkeypatching isolated from one another.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent

SCRIPTS = [
    ("data invariants", "test_data.py"),
    ("catalog + config + page", "test_catalog.py"),
    ("interpreter + matcher + API", "test_matcher.py"),
    ("LLM path + fallback", "test_llm.py"),
    ("polish + stub + offline", "test_polish.py"),
]


def main() -> int:
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    failures = 0

    for label, filename in SCRIPTS:
        print(f"\n{'=' * 62}\n{label}  ({filename})\n{'=' * 62}")
        result = subprocess.run(
            [sys.executable, str(TESTS / filename)], cwd=ROOT, env=env
        )
        if result.returncode != 0:
            failures += 1

    print(f"\n{'=' * 62}")
    if failures:
        print(f"{failures} of {len(SCRIPTS)} suites FAILED")
    else:
        print(f"All {len(SCRIPTS)} suites passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
