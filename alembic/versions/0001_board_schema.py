"""baseline: demand items, match runs, opportunities and board indexes

Revision ID: 0001_board
Revises:
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_board"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "demand_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("site_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("company_name", sa.String(length=120), nullable=False),
        sa.Column("demand_type", sa.String(length=32), nullable=False),
        sa.Column("origin", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("owner_agent_id", sa.String(length=64), nullable=False),
        sa.Column("stage_entered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sla_deadline", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status in ('pending_review','matching','closed')",
            name="ck_demand_status",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_demand_scope",
        "demand_items",
        ["org_id", "site_id", "status", "sla_deadline"],
    )
    op.create_index(
        "ix_demand_owner",
        "demand_items",
        ["org_id", "owner_agent_id", "status"],
    )

    op.create_table(
        "match_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("site_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("demand_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("candidate_count", sa.Integer(), nullable=False),
        sa.Column("pending_candidate_count", sa.Integer(), nullable=False),
        sa.Column("owner_agent_id", sa.String(length=64), nullable=False),
        sa.Column("stage_entered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sla_deadline", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status in ('awaiting_review','reviewed','failed')",
            name="ck_match_status",
        ),
        sa.CheckConstraint(
            "pending_candidate_count >= 0 and candidate_count >= pending_candidate_count",
            name="ck_match_candidate_counts",
        ),
        sa.ForeignKeyConstraint(["demand_id"], ["demand_items.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_match_scope",
        "match_runs",
        ["org_id", "site_id", "status", "sla_deadline"],
    )
    op.create_index(
        "ix_match_owner",
        "match_runs",
        ["org_id", "owner_agent_id", "status"],
    )
    op.create_index("ix_match_demand", "match_runs", ["demand_id"])

    op.create_table(
        "opportunities",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("site_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("demand_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("match_run_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("company_a", sa.String(length=120), nullable=False),
        sa.Column("company_b", sa.String(length=120), nullable=False),
        sa.Column("stage", sa.String(length=32), nullable=False),
        sa.Column("owner_agent_id", sa.String(length=64), nullable=False),
        sa.Column("stage_entered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sla_deadline", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "stage in ('following','offline','won','closed','lost')",
            name="ck_opp_stage",
        ),
        sa.ForeignKeyConstraint(["demand_id"], ["demand_items.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["match_run_id"], ["match_runs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_opp_scope",
        "opportunities",
        ["org_id", "site_id", "stage", "sla_deadline"],
    )
    op.create_index(
        "ix_opp_owner",
        "opportunities",
        ["org_id", "owner_agent_id", "stage"],
    )
    op.create_index(
        "ix_opp_site_deadline",
        "opportunities",
        ["org_id", "site_id", "sla_deadline"],
    )
    op.create_index("ix_opp_demand", "opportunities", ["demand_id"])


def downgrade() -> None:
    op.drop_index("ix_opp_demand", table_name="opportunities")
    op.drop_index("ix_opp_site_deadline", table_name="opportunities")
    op.drop_index("ix_opp_owner", table_name="opportunities")
    op.drop_index("ix_opp_scope", table_name="opportunities")
    op.drop_table("opportunities")
    op.drop_index("ix_match_demand", table_name="match_runs")
    op.drop_index("ix_match_owner", table_name="match_runs")
    op.drop_index("ix_match_scope", table_name="match_runs")
    op.drop_table("match_runs")
    op.drop_index("ix_demand_owner", table_name="demand_items")
    op.drop_index("ix_demand_scope", table_name="demand_items")
    op.drop_table("demand_items")
