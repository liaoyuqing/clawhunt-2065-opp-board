"""Capture EXPLAIN (ANALYZE, BUFFERS) for the three page-query shapes.

Usage:
    python scripts/explain_queries.py --org <uuid> --site <uuid>
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import text  # noqa: E402

from app.db import engine  # noqa: E402

OUT = ROOT / "docs" / "checks" / "query-plan.log"

TEMPLATES = {
    "pending_review": """
        EXPLAIN (ANALYZE, BUFFERS)
        SELECT id, title, company_name, owner_agent_id, stage_entered_at, sla_deadline
        FROM demand_items
        WHERE status = 'pending_review' AND org_id = :org AND site_id = :site
          AND deleted_at IS NULL
        ORDER BY sla_deadline ASC, id ASC
        LIMIT 21
    """,
    "ai_match": """
        EXPLAIN (ANALYZE, BUFFERS)
        SELECT m.id, d.title
        FROM match_runs m JOIN demand_items d ON m.demand_id = d.id
        WHERE m.status = 'awaiting_review' AND m.pending_candidate_count > 0
          AND m.org_id = :org AND m.site_id = :site AND m.deleted_at IS NULL
        ORDER BY m.sla_deadline ASC, m.id ASC
        LIMIT 21
    """,
    "employee_followup": """
        EXPLAIN (ANALYZE, BUFFERS)
        SELECT id, title, company_a, company_b, owner_agent_id, stage_entered_at, sla_deadline
        FROM opportunities
        WHERE stage IN ('following') AND org_id = :org AND site_id = :site
          AND deleted_at IS NULL
        ORDER BY sla_deadline ASC, id ASC
        LIMIT 21
    """,
    "deal": """
        EXPLAIN (ANALYZE, BUFFERS)
        SELECT id, title, company_a, company_b, owner_agent_id, stage_entered_at, sla_deadline
        FROM opportunities
        WHERE stage IN ('won','closed') AND org_id = :org AND site_id = :site
          AND deleted_at IS NULL
        ORDER BY sla_deadline ASC, id ASC
        LIMIT 21
    """,
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--org", default="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
    parser.add_argument("--site", default="bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
    args = parser.parse_args()

    if not os.environ.get("DATABASE_URL"):
        raise SystemExit("DATABASE_URL is required")

    lines: list[str] = []
    with engine.connect() as connection:
        version = connection.scalar(text("show server_version"))
        lines.append(f"server=PostgreSQL {version}")
        lines.append(f"org={args.org} site={args.site}")
        for name, sql in TEMPLATES.items():
            lines.append("")
            lines.append(f"== {name} ==")
            for row in connection.execute(text(sql), {"org": args.org, "site": args.site}):
                lines.append(row[0])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
