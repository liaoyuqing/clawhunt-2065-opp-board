from __future__ import annotations

import uuid

from app.identity import ROLE_MEMBER_MANAGER

BOARD = "/api/opps/board"
EXPECTED = [
    ("pending_review", "item"),
    ("ai_match", "match_run"),
    ("employee_followup", "opportunity"),
    ("offline_meet", "opportunity"),
    ("deal", "opportunity"),
]


def _columns(response):
    body = response.json()
    return {column["key"]: column for column in body["columns"]}


def test_empty_board_exposes_five_columns(client, headers) -> None:
    body = client.get(BOARD, headers=headers()).json()
    assert [(c["key"], c["card_type"]) for c in body["columns"]] == EXPECTED
    assert all(column["items"] == [] for column in body["columns"])
    assert body["scope"]["role"] == "supervisor"


def test_pending_review_column_only_lists_pending_items(
    client, headers, make_demand
) -> None:
    keep = make_demand(title="待审核的需求", status="pending_review")
    make_demand(title="已过审", status="matching")
    make_demand(title="已关闭", status="closed")
    make_demand(title="已删除", status="pending_review", deleted=True)

    column = _columns(client.get(BOARD, headers=headers()))["pending_review"]
    assert [card["id"] for card in column["items"]] == [str(keep.id)]
    assert column["items"][0]["card_type"] == "item"
    assert column["total"] == 1


def test_ai_match_column_requires_pending_candidates(
    client, headers, make_demand, make_match
) -> None:
    demand = make_demand(status="matching")
    run = make_match(demand, pending=4, candidates=6)
    other = make_demand(status="matching")
    make_match(other, status="reviewed", pending=0)
    third = make_demand(status="matching")
    make_match(third, status="awaiting_review", pending=0)
    fourth = make_demand(status="matching")
    make_match(fourth, status="awaiting_review", pending=2, deleted=True)

    column = _columns(client.get(BOARD, headers=headers()))["ai_match"]
    assert [card["id"] for card in column["items"]] == [str(run.id)]
    card = column["items"][0]
    assert card["card_type"] == "match_run"
    assert card["candidate_count"] == 6
    assert column["total"] == 1


def test_followup_column_only_lists_following_opportunities(
    client, headers, make_opp
) -> None:
    keep = make_opp(stage="following", company_a="北辰智造")
    make_opp(stage="offline")
    make_opp(stage="won")

    column = _columns(client.get(BOARD, headers=headers()))["employee_followup"]
    assert [card["id"] for card in column["items"]] == [str(keep.id)]
    assert column["items"][0]["card_type"] == "opportunity"


def test_offline_column_only_lists_offline_opportunities(
    client, headers, make_opp
) -> None:
    keep = make_opp(stage="offline")
    make_opp(stage="following")
    make_opp(stage="closed")

    column = _columns(client.get(BOARD, headers=headers()))["offline_meet"]
    assert [card["id"] for card in column["items"]] == [str(keep.id)]


def test_deal_column_merges_won_and_closed_but_not_lost(
    client, headers, make_opp
) -> None:
    won = make_opp(stage="won")
    closed = make_opp(stage="closed")
    make_opp(stage="lost")
    make_opp(stage="following")

    column = _columns(client.get(BOARD, headers=headers()))["deal"]
    assert {card["id"] for card in column["items"]} == {str(won.id), str(closed.id)}
    assert column["total"] == 2


def test_soft_deleted_rows_never_reach_the_board(
    client, headers, make_demand, make_opp, make_match
) -> None:
    demand = make_demand(status="pending_review", deleted=True)
    make_match(demand, pending=3, deleted=True)
    make_opp(stage="following", deleted=True)
    make_opp(stage="won", deleted=True)

    body = client.get(BOARD, headers=headers()).json()
    assert all(column["items"] == [] for column in body["columns"])


def test_cards_carry_sla_and_next_action_fields(client, headers, make_opp) -> None:
    make_opp(stage="following", deadline=None)
    body = client.get(BOARD, headers=headers()).json()
    card = body["columns"][2]["items"][0]
    assert card["sla_status"] in {"on_time", "due_soon", "overdue"}
    assert isinstance(card["sla_remaining_seconds"], int)
    assert card["stage_dwell_seconds"] >= 0
    assert card["next_action"].startswith("24 小时内")
    assert card["company_a"] == "北辰智造"
    assert card["company_b"] == "云舟数据"
    assert card["owner"] == "agent-1001"


def test_member_scope_also_limits_item_and_match_columns(
    client, headers, make_demand, make_match
) -> None:
    own = make_demand(status="pending_review", owner="agent-1001")
    foreign = make_demand(status="pending_review", owner="agent-2002")
    own_run = make_match(own, pending=2)
    make_match(foreign, pending=2)

    body = client.get(BOARD, headers=headers(agent_id="agent-1001", role=ROLE_MEMBER_MANAGER)).json()
    columns = {c["key"]: c for c in body["columns"]}
    assert [c["id"] for c in columns["pending_review"]["items"]] == [str(own.id)]
    assert [c["id"] for c in columns["ai_match"]["items"]] == [str(own_run.id)]
