"""SQLAlchemy 2 models for demand items, match runs and opportunities."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=text("now()"),
        onupdate=text("now()"),
        nullable=False,
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class DemandItem(TimestampMixin, Base):
    __tablename__ = "demand_items"

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    org_id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    company_name: Mapped[str] = mapped_column(String(120), nullable=False)
    demand_type: Mapped[str] = mapped_column(String(32), nullable=False)
    origin: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    owner_agent_id: Mapped[str] = mapped_column(String(64), nullable=False)
    stage_entered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    sla_deadline: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    __table_args__ = (
        CheckConstraint(
            "status in ('pending_review','matching','closed')",
            name="ck_demand_status",
        ),
        Index(
            "ix_demand_scope",
            "org_id",
            "site_id",
            "status",
            "sla_deadline",
        ),
        Index("ix_demand_owner", "org_id", "owner_agent_id", "status"),
    )


class MatchRun(TimestampMixin, Base):
    __tablename__ = "match_runs"

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    org_id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    demand_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("demand_items.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    candidate_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pending_candidate_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    owner_agent_id: Mapped[str] = mapped_column(String(64), nullable=False)
    stage_entered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    sla_deadline: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    __table_args__ = (
        CheckConstraint(
            "status in ('awaiting_review','reviewed','failed')",
            name="ck_match_status",
        ),
        CheckConstraint(
            "pending_candidate_count >= 0 and candidate_count >= pending_candidate_count",
            name="ck_match_candidate_counts",
        ),
        Index("ix_match_scope", "org_id", "site_id", "status", "sla_deadline"),
        Index("ix_match_owner", "org_id", "owner_agent_id", "status"),
        Index("ix_match_demand", "demand_id"),
    )


class Opportunity(TimestampMixin, Base):
    __tablename__ = "opportunities"

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    org_id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    demand_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("demand_items.id", ondelete="SET NULL"),
        nullable=True,
    )
    match_run_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("match_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    company_a: Mapped[str] = mapped_column(String(120), nullable=False)
    company_b: Mapped[str] = mapped_column(String(120), nullable=False)
    stage: Mapped[str] = mapped_column(String(32), nullable=False)
    owner_agent_id: Mapped[str] = mapped_column(String(64), nullable=False)
    stage_entered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    sla_deadline: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    __table_args__ = (
        CheckConstraint(
            "stage in ('following','offline','won','closed','lost')",
            name="ck_opp_stage",
        ),
        Index("ix_opp_scope", "org_id", "site_id", "stage", "sla_deadline"),
        Index("ix_opp_owner", "org_id", "owner_agent_id", "stage"),
        Index("ix_opp_site_deadline", "org_id", "site_id", "sla_deadline"),
        Index("ix_opp_demand", "demand_id"),
    )
