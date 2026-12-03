"""Seed a small fictional demo dataset for manual API walks.

Usage: python scripts/seed_demo.py
"""

from __future__ import annotations

import os
import uuid
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import text  # noqa: E402

from app.db import SessionLocal, engine  # noqa: E402
from app.seed import seed_board_data  # noqa: E402

ORG_ID = uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
SITE_ID = uuid.UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")


def main() -> int:
    if not os.environ.get("DATABASE_URL"):
        raise SystemExit("DATABASE_URL is required")
    with engine.begin() as connection:
        connection.execute(
            text("truncate match_runs, opportunities, demand_items cascade")
        )
    with SessionLocal() as session:
        counts = seed_board_data(
            session,
            org_id=ORG_ID,
            site_id=SITE_ID,
            owners=("agent-7001", "agent-7002", "agent-7003"),
            demand_count=60,
            match_count=30,
            opportunity_count=120,
            now=datetime.now(timezone.utc),
        )
    print(
        "seeded org={org} site={site} demands={d} matches={m} opportunities={o}".format(
            org=ORG_ID,
            site=SITE_ID,
            d=counts["demands"],
            m=counts["matches"],
            o=counts["opportunities"],
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
