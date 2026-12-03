"""Five-column opportunity board: scope, SLA countdown, keyset paging.

Sort order per column is "SLA urgency". Because the SLA status is a pure
function of how far the deadline is from *now*, ranking the three buckets

    overdue   : deadline <  now
    due_soon  : now <= deadline <= now + 4h
    on_time   : deadline >  now + 4h

is order-equivalent to sorting on (sla_deadline ASC, id ASC). That lets every
column use the (org_id, site_id, status, sla_deadline) index for both the
ORDER BY and the keyset predicate, with no sort node and no OFFSET.
"""

from __future__ import annotations

import base64
import binascii
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.identity import ROLE_MEMBER_MANAGER
from app.models import DemandItem, MatchRun, Opportunity
from app.schemas import BoardCard, BoardColumn, BoardResponse

PAGE_SIZE = 20
SLA_DUE_SOON_SECONDS = 4 * 3600

COLUMN_DEFS: tuple[tuple[str, str, str], ...] = (
    ("pending_review", "需求发布", "item"),
    ("ai_match", "AI 匹配", "match_run"),
    ("employee_followup", "员工跟进", "opportunity"),
    ("offline_meet", "线下对接", "opportunity"),
    ("deal", "成交记录", "opportunity"),
)

NEXT_ACTION: dict[str, str] = {
    "pending_review": "完成需求审核，确认预算与交付范围后送入 AI 匹配。",
    "ai_match": "复核候选企业，保留两到三家进入员工跟进。",
    "employee_followup": "24 小时内完成首次触达并回填跟进纪要。",
    "offline_meet": "确认线下对接时间与地点，会后一个工作日内回填纪要。",
    "deal": "归档成交材料，触发交付启动单。",
}

DEAL_STAGES = ("won", "closed")


@dataclass(frozen=True)
class BoardScope:
    org_id: uuid.UUID
    site_id: uuid.UUID
    role: str
    agent_id: str


@dataclass(frozen=True)
class BoardFilters:
    owner: str | None = None
    demand_type: str | None = None
    origin: str | None = None


@dataclass(frozen=True)
class Cursor:
    column: str
    deadline: datetime
    row_id: uuid.UUID
    rank: int


def sla_remaining_seconds(deadline: datetime, now: datetime) -> int:
    return int((deadline - now).total_seconds())


def sla_status_for(remaining_seconds: int) -> str:
    if remaining_seconds < 0:
        return "overdue"
    if remaining_seconds <= SLA_DUE_SOON_SECONDS:
        return "due_soon"
    return "on_time"


def priority_rank(status: str) -> int:
    return {"overdue": 0, "due_soon": 1, "on_time": 2}[status]


def encode_cursor(column: str, deadline: datetime, row_id: uuid.UUID, rank: int) -> str:
    payload = json.dumps(
        {"c": column, "d": deadline.isoformat(), "i": str(row_id), "r": rank},
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def decode_cursor(column: str, raw: str) -> Cursor:
    try:
        padded = raw + "=" * (-len(raw) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
        if data.get("c") != column:
            raise ValueError("cursor belongs to another column")
        deadline = datetime.fromisoformat(data["d"])
        row_id = uuid.UUID(data["i"])
        rank = int(data["r"])
    except (ValueError, KeyError, TypeError, binascii.Error) as exc:
        raise AppError(422, "invalid_cursor", "cursor is not a valid board cursor") from exc
    if deadline.tzinfo is None:
        deadline = deadline.replace(tzinfo=timezone.utc)
    return Cursor(column=column, deadline=deadline, row_id=row_id, rank=rank)


def _apply_scope(stmt: Select, model, scope: BoardScope, filters: BoardFilters) -> Select:
    stmt = stmt.where(
        model.org_id == scope.org_id,
        model.site_id == scope.site_id,
        model.deleted_at.is_(None),
    )
    if scope.role == ROLE_MEMBER_MANAGER:
        stmt = stmt.where(model.owner_agent_id == scope.agent_id)
    elif filters.owner:
        stmt = stmt.where(model.owner_agent_id == filters.owner)
    return stmt


def _apply_demand_filters(stmt: Select, model, filters: BoardFilters) -> Select:
    if model is DemandItem:
        if filters.demand_type:
            stmt = stmt.where(DemandItem.demand_type == filters.demand_type)
        if filters.origin:
            stmt = stmt.where(DemandItem.origin == filters.origin)
        return stmt
    if filters.demand_type or filters.origin:
        sub = select(DemandItem.id)
        if filters.demand_type:
            sub = sub.where(DemandItem.demand_type == filters.demand_type)
        if filters.origin:
            sub = sub.where(DemandItem.origin == filters.origin)
        stmt = stmt.where(model.demand_id.in_(sub))
    return stmt


def _apply_cursor(stmt: Select, model, cursor: Cursor | None) -> Select:
    if cursor is None:
        return stmt
    return stmt.where(
        or_(
            model.sla_deadline > cursor.deadline,
            and_(model.sla_deadline == cursor.deadline, model.id > cursor.row_id),
        )
    )


def _count(session: Session, stmt: Select) -> int:
    return int(session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)


def _card_common(
    *,
    card_type: str,
    column: str,
    row_id: uuid.UUID,
    title: str,
    company_a: str | None,
    company_b: str | None,
    owner: str,
    stage_entered_at: datetime,
    sla_deadline: datetime,
    now: datetime,
    demand_type: str | None = None,
    origin: str | None = None,
    candidate_count: int | None = None,
) -> BoardCard:
    remaining = sla_remaining_seconds(sla_deadline, now)
    status = sla_status_for(remaining)
    dwell = max(0, int((now - stage_entered_at).total_seconds()))
    return BoardCard(
        card_type=card_type,
        id=str(row_id),
        column=column,
        title=title,
        company_a=company_a,
        company_b=company_b,
        owner=owner,
        stage_entered_at=stage_entered_at,
        stage_dwell_seconds=dwell,
        sla_status=status,
        sla_deadline=sla_deadline,
        sla_remaining_seconds=remaining,
        next_action=NEXT_ACTION[column],
        demand_type=demand_type,
        origin=origin,
        candidate_count=candidate_count,
    )


def _demand_stmt(scope: BoardScope, filters: BoardFilters) -> Select:
    stmt = select(DemandItem).where(DemandItem.status == "pending_review")
    stmt = _apply_scope(stmt, DemandItem, scope, filters)
    return _apply_demand_filters(stmt, DemandItem, filters)


def _match_stmt(scope: BoardScope, filters: BoardFilters) -> Select:
    stmt = (
        select(MatchRun, DemandItem)
        .join(DemandItem, MatchRun.demand_id == DemandItem.id)
        .where(
            MatchRun.status == "awaiting_review",
            MatchRun.pending_candidate_count > 0,
        )
    )
    stmt = _apply_scope(stmt, MatchRun, scope, filters)
    return _apply_demand_filters(stmt, DemandItem, filters)


def _opportunity_stmt(stage: str | tuple[str, ...], scope: BoardScope, filters: BoardFilters) -> Select:
    condition = Opportunity.stage == stage if isinstance(stage, str) else Opportunity.stage.in_(stage)
    stmt = select(Opportunity).where(condition)
    stmt = _apply_scope(stmt, Opportunity, scope, filters)
    return _apply_demand_filters(stmt, Opportunity, filters)


COLUMN_STAGES: dict[str, tuple[str, ...]] = {
    "employee_followup": ("following",),
    "offline_meet": ("offline",),
    "deal": DEAL_STAGES,
}


def stages_for_column(column: str) -> tuple[str, ...]:
    return COLUMN_STAGES[column]


def build_board(
    session: Session,
    scope: BoardScope,
    filters: BoardFilters,
    cursors: dict[str, Cursor] | None = None,
    now: datetime | None = None,
    limit: int = PAGE_SIZE,
) -> BoardResponse:
    moment = now or datetime.now(timezone.utc)
    cursors = cursors or {}
    columns: list[BoardColumn] = []

    for key, title, card_type in COLUMN_DEFS:
        cursor = cursors.get(key)
        if key == "pending_review":
            base = _demand_stmt(scope, filters)
            model = DemandItem
        elif key == "ai_match":
            base = _match_stmt(scope, filters)
            model = MatchRun
        else:
            base = _opportunity_stmt(stages_for_column(key), scope, filters)
            model = Opportunity

        total = _count(session, base)
        page_stmt = (
            _apply_cursor(base.order_by(model.sla_deadline.asc(), model.id.asc()), model, cursor)
            .limit(limit + 1)
        )
        rows = session.execute(page_stmt).all()
        has_more = len(rows) > limit
        rows = rows[:limit]

        cards: list[BoardCard] = []
        for row in rows:
            if key == "pending_review":
                demand = row[0]
                card = _card_common(
                    card_type=card_type,
                    column=key,
                    row_id=demand.id,
                    title=demand.title,
                    company_a=demand.company_name,
                    company_b=None,
                    owner=demand.owner_agent_id,
                    stage_entered_at=demand.stage_entered_at,
                    sla_deadline=demand.sla_deadline,
                    now=moment,
                    demand_type=demand.demand_type,
                    origin=demand.origin,
                )
            elif key == "ai_match":
                run, demand = row[0], row[1]
                card = _card_common(
                    card_type=card_type,
                    column=key,
                    row_id=run.id,
                    title=demand.title,
                    company_a=demand.company_name,
                    company_b=None,
                    owner=run.owner_agent_id,
                    stage_entered_at=run.stage_entered_at,
                    sla_deadline=run.sla_deadline,
                    now=moment,
                    demand_type=demand.demand_type,
                    origin=demand.origin,
                    candidate_count=run.candidate_count,
                )
            else:
                opp = row[0]
                card = _card_common(
                    card_type=card_type,
                    column=key,
                    row_id=opp.id,
                    title=opp.title,
                    company_a=opp.company_a,
                    company_b=opp.company_b,
                    owner=opp.owner_agent_id,
                    stage_entered_at=opp.stage_entered_at,
                    sla_deadline=opp.sla_deadline,
                    now=moment,
                )
            cards.append(card)

        next_cursor = None
        if has_more and cards and cards[-1].sla_deadline is not None:
            tail = rows[-1]
            tail_id = tail[0].id
            tail_deadline = tail[0].sla_deadline
            next_cursor = encode_cursor(
                key,
                tail_deadline,
                tail_id,
                priority_rank(cards[-1].sla_status),
            )

        columns.append(
            BoardColumn(
                key=key,
                title=title,
                card_type=card_type,
                total=total,
                limit=limit,
                items=cards,
                next_cursor=next_cursor,
            )
        )

    return BoardResponse(
        generated_at=moment,
        scope={
            "org_id": str(scope.org_id),
            "site_id": str(scope.site_id),
            "role": scope.role,
            "agent_id": scope.agent_id,
        },
        columns=columns,
    )
