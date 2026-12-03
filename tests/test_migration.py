from __future__ import annotations

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.db import engine

TABLES = ("demand_items", "match_runs", "opportunities")
INDEXES = (
    "ix_demand_scope",
    "ix_demand_owner",
    "ix_match_scope",
    "ix_match_owner",
    "ix_match_demand",
    "ix_opp_scope",
    "ix_opp_owner",
    "ix_opp_site_deadline",
    "ix_opp_demand",
)


def _table_exists(name: str) -> bool:
    with engine.connect() as connection:
        return connection.scalar(text("select to_regclass(:name)"), {"name": f"public.{name}"}) is not None


def test_upgrade_creates_tables_and_board_indexes() -> None:
    assert all(_table_exists(table) for table in TABLES)
    with engine.connect() as connection:
        indexes = set(
            connection.execute(
                text(
                    "select indexname from pg_indexes "
                    "where schemaname = 'public' and tablename = any(:tables)"
                ),
                {"tables": list(TABLES)},
            ).scalars()
        )
    assert set(INDEXES) <= indexes


def test_downgrade_then_upgrade_round_trips() -> None:
    config = Config("alembic.ini")
    command.downgrade(config, "base")
    assert not any(_table_exists(table) for table in TABLES)

    command.upgrade(config, "head")
    assert all(_table_exists(table) for table in TABLES)
    with engine.connect() as connection:
        version = connection.scalar(text("select version_num from alembic_version"))
    assert version == "0001_board"
