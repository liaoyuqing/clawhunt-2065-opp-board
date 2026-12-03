"""Deterministic fictional dataset for the board (no real company data)."""

from __future__ import annotations

import random
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import insert
from sqlalchemy.orm import Session

from app.models import DemandItem, MatchRun, Opportunity

COMPANY_NAMES = (
    "北辰智造",
    "云舟数据",
    "青禾供应链",
    "澜川精工",
    "启明材料",
    "衡远物流",
    "禾木设计",
    "星桥电子",
    "澄明医疗",
    "南岭能源",
    "白鹭文创",
    "长风装备",
    "砺石软件",
    "怡然食品",
    "天工检测",
    "沐光新材",
    "归禾农业",
    "苍梧机械",
    "知远咨询",
    "海隅生物",
    "松间环保",
    "同尘建筑",
    "望舒光电",
    "安澜安防",
)

DEMAND_TYPES = ("procurement", "channel", "tech", "venue")
ORIGINS = ("inbound", "referral", "event", "campaign")
OPP_STAGES = ("following", "offline", "won", "closed")


def _deadline(rng: random.Random, now: datetime) -> datetime:
    bucket = rng.random()
    if bucket < 0.35:
        offset = -rng.randint(600, 3 * 86400)
    elif bucket < 0.65:
        offset = rng.randint(0, 4 * 3600)
    else:
        offset = rng.randint(4 * 3600 + 60, 7 * 86400)
    return now + timedelta(seconds=offset)


def seed_board_data(
    session: Session,
    *,
    org_id: uuid.UUID,
    site_id: uuid.UUID,
    owners: tuple[str, ...],
    demand_count: int = 4000,
    match_count: int = 2500,
    opportunity_count: int = 10000,
    seed: int = 2065,
    now: datetime | None = None,
) -> dict[str, int]:
    rng = random.Random(seed)
    moment = now or datetime.now(timezone.utc)
    demand_rows: list[dict] = []
    demand_ids: list[uuid.UUID] = []

    pending_target = int(demand_count * 0.3)
    for index in range(demand_count):
        demand_id = uuid.uuid4()
        demand_ids.append(demand_id)
        status = "pending_review" if index < pending_target else "matching"
        demand_rows.append(
            {
                "id": demand_id,
                "org_id": org_id,
                "site_id": site_id,
                "title": f"需求 {index + 1:05d} · {DEMAND_TYPES[index % 4]}",
                "company_name": COMPANY_NAMES[index % len(COMPANY_NAMES)],
                "demand_type": DEMAND_TYPES[index % len(DEMAND_TYPES)],
                "origin": ORIGINS[index % len(ORIGINS)],
                "status": status,
                "owner_agent_id": owners[index % len(owners)],
                "stage_entered_at": moment - timedelta(seconds=rng.randint(3600, 864000)),
                "sla_deadline": _deadline(rng, moment),
            }
        )
    session.execute(insert(DemandItem), demand_rows)

    match_rows: list[dict] = []
    matching_ids = demand_ids[pending_target:]
    for index in range(min(match_count, len(matching_ids))):
        candidates = rng.randint(2, 9)
        match_rows.append(
            {
                "id": uuid.uuid4(),
                "org_id": org_id,
                "site_id": site_id,
                "demand_id": matching_ids[index],
                "status": "awaiting_review" if index % 4 else "reviewed",
                "candidate_count": candidates,
                "pending_candidate_count": candidates if index % 4 else 0,
                "owner_agent_id": owners[index % len(owners)],
                "stage_entered_at": moment - timedelta(seconds=rng.randint(3600, 432000)),
                "sla_deadline": _deadline(rng, moment),
            }
        )
    session.execute(insert(MatchRun), match_rows)

    opportunity_rows: list[dict] = []
    for index in range(opportunity_count):
        company_a = COMPANY_NAMES[index % len(COMPANY_NAMES)]
        company_b = COMPANY_NAMES[(index * 7 + 3) % len(COMPANY_NAMES)]
        stage = OPP_STAGES[index % len(OPP_STAGES)]
        opportunity_rows.append(
            {
                "id": uuid.uuid4(),
                "org_id": org_id,
                "site_id": site_id,
                "demand_id": demand_ids[index % len(demand_ids)],
                "match_run_id": None,
                "title": f"{company_a} × {company_b} 资源对接",
                "company_a": company_a,
                "company_b": company_b,
                "stage": stage,
                "owner_agent_id": owners[index % len(owners)],
                "stage_entered_at": moment - timedelta(seconds=rng.randint(3600, 864000)),
                "sla_deadline": _deadline(rng, moment),
            }
        )
    session.execute(insert(Opportunity), opportunity_rows)
    session.commit()

    return {
        "demands": len(demand_rows),
        "matches": len(match_rows),
        "opportunities": len(opportunity_rows),
    }
