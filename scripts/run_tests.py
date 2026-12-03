"""Run the test suite and capture a UTF-8 log plus per-file counts.

Usage: python scripts/run_tests.py [pytest args...]
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "docs" / "checks" / "pytest-full.log"
TESTS = sorted((ROOT / "tests").glob("test_*.py"))


def run(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "pytest", *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def main() -> int:
    full = run(["-q", "-o", "addopts=", *sys.argv[1:]])
    LOG.parent.mkdir(parents=True, exist_ok=True)
    LOG.write_text(full.stdout + full.stderr, encoding="utf-8")

    lines = [full.stdout.strip().splitlines()[-1]] if full.stdout.strip() else []
    print(lines[0] if lines else "(no output)")
    print()
    print("per-file:")
    for path in TESTS:
        result = run(["-q", "-o", "addopts=", "--no-header", str(path.relative_to(ROOT))])
        tail = [l for l in result.stdout.splitlines() if "passed" in l or "failed" in l or "error" in l]
        summary = tail[-1] if tail else "?"
        match = re.search(r"(\d+) passed", summary)
        count = match.group(1) if match else "?"
        print(f"  {path.name}: {count} passed   ({summary.strip()})")
    return full.returncode


if __name__ == "__main__":
    raise SystemExit(main())
