"""Benchmark GET /api/opps/board on 10k fictional opportunities.

Usage (from the repository root, with DATABASE_URL pointing at the bench DB):

    python scripts/bench_board.py --requests 200

The script reseeds the bench database, warms up, then measures end-to-end
requests through the ASGI app (routing, auth, SQL, serialisation).
"""

from __future__ import annotations

import argparse
import math
import os
import platform
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db import SessionLocal, engine  # noqa: E402
from app.identity import build_token  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed_board_data  # noqa: E402

ORG_ID = uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
SITE_ID = uuid.UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
OWNERS = ("agent-7001", "agent-7002", "agent-7003", "agent-7004")
LOG_PATH = ROOT / "docs" / "checks" / "bench-board.log"


def percentile(values: list[float], ratio: float) -> float:
    ordered = sorted(values)
    index = max(0, math.ceil(ratio * len(ordered)) - 1)
    return ordered[index]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--requests", type=int, default=200)
    parser.add_argument("--warmup", type=int, default=20)
    args = parser.parse_args()

    url = os.environ.get("DATABASE_URL", "")
    if "clawhunt2065" not in url or url.rsplit("/", 1)[-1].endswith("_test"):
        raise SystemExit("DATABASE_URL must point at the clawhunt2065 bench database")

    key = os.environ["IDENTITY_SIGNING_KEY"]
    with engine.begin() as connection:
        connection.execute(
            text("truncate match_runs, opportunities, demand_items cascade")
        )
    with SessionLocal() as session:
        counts = seed_board_data(
            session,
            org_id=ORG_ID,
            site_id=SITE_ID,
            owners=OWNERS,
            demand_count=4000,
            match_count=2500,
            opportunity_count=10000,
            now=datetime.now(timezone.utc),
        )

    client = TestClient(app)
    headers = {
        "X-Agent-Token": build_token("agent-7001", "supervisor", key),
        "X-Org-Id": str(ORG_ID),
        "X-Site-Id": str(SITE_ID),
    }

    for _ in range(args.warmup):
        assert client.get("/api/opps/board", headers=headers).status_code == 200

    samples: list[float] = []
    for _ in range(args.requests):
        started = time.perf_counter()
        response = client.get("/api/opps/board", headers=headers)
        samples.append((time.perf_counter() - started) * 1000.0)
        assert response.status_code == 200

    p50 = percentile(samples, 0.50)
    p95 = percentile(samples, 0.95)
    worst = max(samples)
    gate = "PASS" if p95 < 500.0 else "FAIL"

    with engine.connect() as connection:
        server_version = connection.scalar(text("show server_version"))

    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    log_lines = [
        f"server=PostgreSQL {server_version} python={platform.python_version()} platform={platform.platform()}",
        f"dataset demands={counts['demands']} matches={counts['matches']} opportunities={counts['opportunities']}",
        f"requests={args.requests} warmup={args.warmup} limit=20 role=supervisor columns=5",
        f"p50_ms={p50:.2f} p95_ms={p95:.2f} max_ms={worst:.2f} p95_budget_ms=500 gate={gate}",
    ]
    LOG_PATH.write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    print(log_lines[-1])
    return 0 if gate == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
