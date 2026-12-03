"""Shared fixtures. Destructive tests refuse to run against a non-test database."""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

if not os.environ.get("DATABASE_URL") or not os.environ.get("IDENTITY_SIGNING_KEY"):
    raise RuntimeError(
        "tests need DATABASE_URL and IDENTITY_SIGNING_KEY exported "
        "(see README: Testing)"
    )
if not os.environ["DATABASE_URL"].rsplit("/", 1)[-1].endswith("_test"):
    raise RuntimeError("refusing to run destructive tests against a non-test database")

from app.db import SessionLocal, engine  # noqa: E402
from app.identity import build_token  # noqa: E402
from app.main import app  # noqa: E402
from app.models import DemandItem, MatchRun, Opportunity  # noqa: E402

ORG_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")
SITE_ID = uuid.UUID("22222222-2222-4222-8222-222222222222")
OTHER_SITE_ID = uuid.UUID("33333333-3333-4333-8333-333333333333")

TABLES = "match_runs, opportunities, demand_items"


@pytest.fixture(scope="session", autouse=True)
def migrated_schema() -> None:
    config = Config("alembic.ini")
    command.upgrade(config, "head")


@pytest.fixture(autouse=True)
def clean_tables(migrated_schema) -> None:
    with engine.begin() as connection:
        connection.execute(text(f"truncate {TABLES} cascade"))


@pytest.fixture()
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture()
def headers():
    key = os.environ["IDENTITY_SIGNING_KEY"]

    def _headers(
        agent_id: str = "agent-1001",
        role: str = "supervisor",
        org_id: uuid.UUID = ORG_ID,
        site_id: uuid.UUID = SITE_ID,
        issued_at: int | None = None,
    ) -> dict[str, str]:
        return {
            "X-Agent-Token": build_token(agent_id, role, key, issued_at),
            "X-Org-Id": str(org_id),
            "X-Site-Id": str(site_id),
        }

    return _headers


def _now() -> datetime:
    return datetime.now(timezone.utc)


@pytest.fixture()
def make_demand(db):
    def _make(
        *,
        title: str = "虚构需求",
        company: str = "北辰智造",
        status: str = "pending_review",
        owner: str = "agent-1001",
        demand_type: str = "procurement",
        origin: str = "inbound",
        deadline: datetime | None = None,
        org_id: uuid.UUID = ORG_ID,
        site_id: uuid.UUID = SITE_ID,
        deleted: bool = False,
    ) -> DemandItem:
        demand = DemandItem(
            id=uuid.uuid4(),
            org_id=org_id,
            site_id=site_id,
            title=title,
            company_name=company,
            demand_type=demand_type,
            origin=origin,
            status=status,
            owner_agent_id=owner,
            stage_entered_at=_now() - timedelta(hours=6),
            sla_deadline=deadline or (_now() + timedelta(hours=6)),
            deleted_at=_now() if deleted else None,
        )
        db.add(demand)
        db.commit()
        return demand

    return _make


@pytest.fixture()
def make_match(db):
    def _make(
        demand: DemandItem,
        *,
        status: str = "awaiting_review",
        candidates: int = 5,
        pending: int = 3,
        owner: str | None = None,
        deadline: datetime | None = None,
        deleted: bool = False,
    ) -> MatchRun:
        run = MatchRun(
            id=uuid.uuid4(),
            org_id=demand.org_id,
            site_id=demand.site_id,
            demand_id=demand.id,
            status=status,
            candidate_count=candidates,
            pending_candidate_count=pending,
            owner_agent_id=owner or demand.owner_agent_id,
            stage_entered_at=_now() - timedelta(hours=2),
            sla_deadline=deadline or (_now() + timedelta(hours=3)),
            deleted_at=_now() if deleted else None,
        )
        db.add(run)
        db.commit()
        return run

    return _make


@pytest.fixture()
def make_opp(db):
    def _make(
        *,
        stage: str = "following",
        owner: str = "agent-1001",
        company_a: str = "北辰智造",
        company_b: str = "云舟数据",
        deadline: datetime | None = None,
        org_id: uuid.UUID = ORG_ID,
        site_id: uuid.UUID = SITE_ID,
        deleted: bool = False,
    ) -> Opportunity:
        opp = Opportunity(
            id=uuid.uuid4(),
            org_id=org_id,
            site_id=site_id,
            title=f"{company_a} × {company_b} 资源对接",
            company_a=company_a,
            company_b=company_b,
            stage=stage,
            owner_agent_id=owner,
            stage_entered_at=_now() - timedelta(hours=10),
            sla_deadline=deadline or (_now() + timedelta(hours=8)),
            deleted_at=_now() if deleted else None,
        )
        db.add(opp)
        db.commit()
        return opp

    return _make
