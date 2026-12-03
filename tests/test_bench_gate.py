from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

from sqlalchemy import event

from app.db import engine

BOARD = "/api/opps/board"
LOG = Path("docs/checks/bench-board.log")


def _parse_log() -> dict[str, str]:
    text = LOG.read_text(encoding="utf-8")
    values: dict[str, str] = {}
    dataset = re.search(
        r"dataset demands=\d+ matches=\d+ opportunities=\d+", text
    )
    assert dataset, f"missing dataset line in {LOG}"
    values["dataset"] = dataset.group(0)
    for key in ("p50_ms", "p95_ms", "max_ms", "gate"):
        match = re.search(rf"{key}=([^\s]+)", text)
        assert match, f"missing {key} in {LOG}"
        values[key] = match.group(1)
    return values


def test_benchmark_log_proves_p95_under_budget() -> None:
    values = _parse_log()
    assert "opportunities=10000" in values["dataset"]
    p95 = float(values["p95_ms"])
    assert p95 < 500.0
    assert float(values["p50_ms"]) < p95
    assert values["gate"] == "PASS"


def test_page_queries_use_limit_without_offset(client, headers) -> None:
    statements: list[str] = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", capture)
    try:
        response = client.get(BOARD, headers=headers())
    finally:
        event.remove(engine, "before_cursor_execute", capture)

    assert response.status_code == 200
    page_queries = [
        s for s in statements if "FROM opportunities" in s and "ORDER BY" in s
    ]
    assert len(page_queries) == 3  # following, offline, deal share the shape
    assert all("LIMIT" in s for s in page_queries)
    assert not any("OFFSET" in s for s in statements)

def test_bench_refuses_a_test_database() -> None:
    env = dict(os.environ)
    env["DATABASE_URL"] = env["DATABASE_URL"].rsplit("/", 1)[0] + "/clawhunt2065_test"
    env["IDENTITY_SIGNING_KEY"] = os.environ["IDENTITY_SIGNING_KEY"]
    proc = subprocess.run(
        [sys.executable, "scripts/bench_board.py", "--requests", "1"],
        capture_output=True,
        text=True,
        env=env,
        timeout=180,
    )
    output = proc.stdout + proc.stderr
    assert proc.returncode != 0, output
    assert "must point at the clawhunt2065 bench database" in output, output
