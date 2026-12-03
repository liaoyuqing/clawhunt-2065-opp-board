"""Response models for the opportunity board."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class BoardCard(BaseModel):
    model_config = ConfigDict(extra="forbid")

    card_type: str = Field(pattern="^(item|match_run|opportunity)$")
    id: str
    column: str
    title: str
    company_a: str | None = None
    company_b: str | None = None
    owner: str
    stage_entered_at: datetime
    stage_dwell_seconds: int = Field(ge=0)
    sla_status: str = Field(pattern="^(on_time|due_soon|overdue)$")
    sla_deadline: datetime
    sla_remaining_seconds: int
    next_action: str
    demand_type: str | None = None
    origin: str | None = None
    candidate_count: int | None = Field(default=None, ge=0)


class BoardColumn(BaseModel):
    key: str
    title: str
    card_type: str
    total: int
    limit: int
    items: list[BoardCard]
    next_cursor: str | None = None


class BoardResponse(BaseModel):
    generated_at: datetime
    scope: dict[str, str]
    columns: list[BoardColumn]
