from __future__ import annotations

import uuid

from app.identity import ROLE_MEMBER_MANAGER, ROLE_OPP_MANAGER, ROLE_SUPERVISOR

BOARD = "/api/opps/board"


def _columns(response):
    return {column["key"]: column for column in response.json()["columns"]}


def test_member_manager_sees_only_own_opportunities(
    client, headers, make_opp
) -> None:
    mine = make_opp(stage="following", owner="agent-1001")
    make_opp(stage="following", owner="agent-2002")
    my_deal = make_opp(stage="won", owner="agent-1001")
    make_opp(stage="won", owner="agent-2002")

    columns = _columns(
        client.get(
            BOARD,
            headers=headers(agent_id="agent-1001", role=ROLE_MEMBER_MANAGER),
        )
    )
    assert [c["id"] for c in columns["employee_followup"]["items"]] == [str(mine.id)]
    assert [c["id"] for c in columns["deal"]["items"]] == [str(my_deal.id)]
    assert columns["employee_followup"]["total"] == 1


def test_member_manager_cannot_ask_for_another_owner(
    client, headers, make_opp
) -> None:
    make_opp(stage="following", owner="agent-2002")
    response = client.get(
        BOARD,
        headers=headers(agent_id="agent-1001", role=ROLE_MEMBER_MANAGER),
        params={"owner": "agent-2002"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "scope_forbidden"


def test_member_manager_may_repeat_own_owner_filter(
    client, headers, make_opp
) -> None:
    make_opp(stage="following", owner="agent-1001")
    response = client.get(
        BOARD,
        headers=headers(agent_id="agent-1001", role=ROLE_MEMBER_MANAGER),
        params={"owner": "agent-1001"},
    )
    assert response.status_code == 200


def test_site_wide_roles_see_every_owner_at_the_site(
    client, headers, make_opp
) -> None:
    make_opp(stage="offline", owner="agent-1001")
    make_opp(stage="offline", owner="agent-2002")
    for role in (ROLE_OPP_MANAGER, ROLE_SUPERVISOR):
        columns = _columns(client.get(BOARD, headers=headers(role=role)))
        assert columns["offline_meet"]["total"] == 2


def test_owner_filter_narrows_site_wide_roles(client, headers, make_opp) -> None:
    keep = make_opp(stage="offline", owner="agent-2002")
    make_opp(stage="offline", owner="agent-1001")
    columns = _columns(
        client.get(BOARD, headers=headers(role=ROLE_OPP_MANAGER), params={"owner": "agent-2002"})
    )
    assert [c["id"] for c in columns["offline_meet"]["items"]] == [str(keep.id)]


def test_other_org_rows_with_same_site_are_invisible(
    client, headers, make_opp
) -> None:
    other_org = uuid.UUID("44444444-4444-4444-8444-444444444444")
    make_opp(stage="following", owner="agent-1001", org_id=other_org)
    columns = _columns(client.get(BOARD, headers=headers()))
    assert columns["employee_followup"]["total"] == 0


def test_cross_tenant_request_writes_nothing(client, headers, make_opp) -> None:
    from sqlalchemy import func, select

    from app.db import SessionLocal
    from app.models import Opportunity

    make_opp(stage="following")
    with SessionLocal() as session:
        before = session.scalar(select(func.count()).select_from(Opportunity))
    response = client.get(
        BOARD,
        headers=headers(),
        params={"site_id": "55555555-5555-4555-8555-555555555555"},
    )
    assert response.status_code == 404
    with SessionLocal() as session:
        after = session.scalar(select(func.count()).select_from(Opportunity))
    assert before == after == 1
