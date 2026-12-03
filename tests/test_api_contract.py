from __future__ import annotations

import uuid

from app.db import SessionLocal
from app.models import Opportunity

BOARD = "/api/opps/board"
SITE_ID = uuid.UUID("22222222-2222-4222-8222-222222222222")


def test_response_contract_and_page_size(client, headers) -> None:
    response = client.get(BOARD, headers=headers())
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    body = response.json()
    assert set(body) == {"generated_at", "scope", "columns"}
    assert body["scope"] == {
        "org_id": "11111111-1111-4111-8111-111111111111",
        "site_id": str(SITE_ID),
        "role": "supervisor",
        "agent_id": "agent-1001",
    }
    for column in body["columns"]:
        assert set(column) == {
            "key",
            "title",
            "card_type",
            "total",
            "limit",
            "items",
            "next_cursor",
        }
        assert column["limit"] == 20


def test_matching_site_query_parameter_is_accepted(client, headers) -> None:
    response = client.get(BOARD, headers=headers(), params={"site_id": str(SITE_ID)})
    assert response.status_code == 200


def test_non_uuid_site_query_is_422(client, headers) -> None:
    response = client.get(BOARD, headers=headers(), params={"site_id": "site-1"})
    assert response.status_code == 422


def test_card_shape_is_stable(client, headers, make_opp) -> None:
    make_opp(stage="following")
    card = client.get(BOARD, headers=headers()).json()["columns"][2]["items"][0]
    assert set(card) == {
        "card_type",
        "id",
        "column",
        "title",
        "company_a",
        "company_b",
        "owner",
        "stage_entered_at",
        "stage_dwell_seconds",
        "sla_status",
        "sla_deadline",
        "sla_remaining_seconds",
        "next_action",
        "demand_type",
        "origin",
        "candidate_count",
    }
    assert card["column"] == "employee_followup"
    assert card["candidate_count"] is None


def test_demand_type_and_origin_filters_apply_to_all_columns(
    client, headers, make_demand, make_opp
) -> None:
    keep = make_demand(status="pending_review", demand_type="tech", origin="event")
    make_demand(status="pending_review", demand_type="venue", origin="event")
    make_opp(stage="following")
    response = client.get(
        BOARD, headers=headers(), params={"demand_type": "tech", "origin": "event"}
    )
    columns = {c["key"]: c for c in response.json()["columns"]}
    assert [c["id"] for c in columns["pending_review"]["items"]] == [str(keep.id)]
    assert columns["employee_followup"]["total"] == 0


def test_read_only_board_never_writes(client, headers, make_opp) -> None:
    make_opp(stage="following")
    with SessionLocal() as session:
        before = session.query(Opportunity).count()
    client.get(BOARD, headers=headers())
    with SessionLocal() as session:
        after = session.query(Opportunity).count()
    assert before == after
