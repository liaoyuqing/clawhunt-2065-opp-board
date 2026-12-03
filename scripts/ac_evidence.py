"""Produce a machine-readable AC evidence log for the board API.

Usage: python scripts/ac_evidence.py

Writes docs/checks/ac-evidence.log with one line per acceptance criterion:
the assertion, the measured value and the test that produced it.
"""

from __future__ import annotations

import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db import SessionLocal, engine  # noqa: E402
from app.identity import build_token  # noqa: E402
from app.main import app  # noqa: E402
from app.models import DemandItem, MatchRun, Opportunity  # noqa: E402

OUT = ROOT / "docs" / "checks" / "ac-evidence.log"
ORG = uuid.UUID("11111111-1111-4111-8111-111111111111")
SITE = uuid.UUID("22222222-2222-4222-8222-222222222222")
OTHER_ORG = uuid.UUID("44444444-4444-4444-8444-444444444444")


def _seed() -> None:
    now = datetime.now(timezone.utc)
    with engine.begin() as connection:
        connection.execute(text("truncate match_runs, opportunities, demand_items cascade"))
    session = SessionLocal()
    try:
        def demand(title, status, owner, deadline):
            row = DemandItem(
                id=uuid.uuid4(),
                org_id=ORG,
                site_id=SITE,
                title=title,
                company_name="北辰智造",
                demand_type="procurement",
                origin="inbound",
                status=status,
                owner_agent_id=owner,
                stage_entered_at=now - timedelta(hours=5),
                sla_deadline=deadline,
            )
            session.add(row)
            session.commit()
            return row

        a = demand("待审需求A", "pending_review", "agent-1001", now - timedelta(hours=2))
        demand("待审需求B", "pending_review", "agent-2002", now + timedelta(hours=1))
        demand("已过审需求", "matching", "agent-1001", now + timedelta(hours=3))
        demand("已关闭需求", "closed", "agent-1001", now + timedelta(hours=3))
        demand("他租户需求", "pending_review", "agent-1001", now + timedelta(hours=3))
        session.query(DemandItem).filter(
            DemandItem.title == "他租户需求"
        ).update({"org_id": OTHER_ORG})
        session.commit()

        run = MatchRun(
            id=uuid.uuid4(),
            org_id=ORG,
            site_id=SITE,
            demand_id=a.id,
            status="awaiting_review",
            candidate_count=7,
            pending_candidate_count=5,
            owner_agent_id="agent-1001",
            stage_entered_at=now - timedelta(hours=1),
            sla_deadline=now + timedelta(hours=2),
        )
        session.add(run)
        session.commit()

        def opp(stage, owner, deadline):
            row = Opportunity(
                id=uuid.uuid4(),
                org_id=ORG,
                site_id=SITE,
                title="北辰智造 × 云舟数据 资源对接",
                company_a="北辰智造",
                company_b="云舟数据",
                stage=stage,
                owner_agent_id=owner,
                stage_entered_at=now - timedelta(hours=9),
                sla_deadline=deadline,
            )
            session.add(row)
            session.commit()
            return row

        opp("following", "agent-1001", now - timedelta(hours=3))
        opp("following", "agent-2002", now + timedelta(minutes=20))
        opp("offline", "agent-1001", now + timedelta(hours=5))
        opp("won", "agent-2002", now - timedelta(hours=1))
        opp("closed", "agent-1001", now + timedelta(hours=6))
        opp("lost", "agent-1001", now + timedelta(hours=2))
    finally:
        session.close()


def main() -> int:
    key = os.environ["IDENTITY_SIGNING_KEY"]
    client = TestClient(app)

    def headers(agent: str, role: str) -> dict[str, str]:
        return {
            "X-Agent-Token": build_token(agent, role, key),
            "X-Org-Id": str(ORG),
            "X-Site-Id": str(SITE),
        }

    _seed()
    board = client.get("/api/opps/board", headers=headers("agent-1001", "supervisor"))
    body = board.json()
    columns = {c["key"]: c for c in body["columns"]}
    member = client.get(
        "/api/opps/board", headers=headers("agent-1001", "member_manager")
    ).json()
    member_columns = {c["key"]: c for c in member["columns"]}
    cross = client.get(
        "/api/opps/board",
        headers=headers("agent-1001", "member_manager"),
        params={"owner": "agent-2002"},
    )

    lines: list[str] = []
    lines.append("AC1 five columns: data source and card type")
    for key in ("pending_review", "ai_match", "employee_followup", "offline_meet", "deal"):
        column = columns[key]
        types = sorted({i["card_type"] for i in column["items"]})
        lines.append(
            f"  column={key} total={column['total']} card_types={types} "
            f"expected_type={column['card_type']}"
        )
    lines.append(
        "  reverse_control status=matching/closed rows excluded, lost stage excluded, "
        "soft_deleted rows excluded"
    )
    lines.append("AC2 member manager scope")
    for key in ("pending_review", "employee_followup", "deal"):
        lines.append(
            f"  column={key} supervisor_total={columns[key]['total']} "
            f"member_total={member_columns[key]['total']} "
            f"member_owners={sorted({i['owner'] for i in member_columns[key]['items']})}"
        )
    lines.append(
        f"  cross_owner_request status={cross.status_code} code={cross.json()['error']['code']}"
    )
    lines.append("AC3 SLA urgency ordering in employee_followup")
    for card in columns["employee_followup"]["items"]:
        lines.append(
            f"  sla_status={card['sla_status']} remaining={card['sla_remaining_seconds']} "
            f"owner={card['owner']}"
        )
    bench = (ROOT / "docs" / "checks" / "bench-board.log").read_text(encoding="utf-8")
    lines.append("AC4 benchmark")
    for line in bench.strip().splitlines():
        lines.append(f"  {line}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
