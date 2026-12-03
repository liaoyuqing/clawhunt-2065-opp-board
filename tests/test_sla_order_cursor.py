from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.services.board import sla_status_for

BOARD = "/api/opps/board"


def _columns(response):
    return {column["key"]: column for column in response.json()["columns"]}


def test_sla_status_boundaries() -> None:
    assert sla_status_for(-1) == "overdue"
    assert sla_status_for(0) == "due_soon"
    assert sla_status_for(14400) == "due_soon"
    assert sla_status_for(14401) == "on_time"


def test_column_order_is_by_sla_urgency(client, headers, make_opp) -> None:
    now = datetime.now(timezone.utc)
    ordered = [
        make_opp(stage="following", deadline=now - timedelta(hours=2)),
        make_opp(stage="following", deadline=now - timedelta(hours=1)),
        make_opp(stage="following", deadline=now + timedelta(minutes=10)),
        make_opp(stage="following", deadline=now + timedelta(minutes=30)),
        make_opp(stage="following", deadline=now + timedelta(hours=5)),
        make_opp(stage="following", deadline=now + timedelta(hours=6)),
    ]
    column = _columns(client.get(BOARD, headers=headers()))["employee_followup"]
    assert [c["id"] for c in column["items"]] == [str(o.id) for o in ordered]
    statuses = [c["sla_status"] for c in column["items"]]
    assert statuses == ["overdue", "overdue", "due_soon", "due_soon", "on_time", "on_time"]
    remainings = [c["sla_remaining_seconds"] for c in column["items"]]
    assert remainings == sorted(remainings)
    assert remainings[0] < 0 < remainings[-1]


def test_equal_deadlines_break_ties_by_id(client, headers, make_opp) -> None:
    deadline = datetime.now(timezone.utc) + timedelta(hours=1)
    first = make_opp(stage="offline", deadline=deadline)
    second = make_opp(stage="offline", deadline=deadline)
    column = _columns(client.get(BOARD, headers=headers()))["offline_meet"]
    got = [c["id"] for c in column["items"]]
    assert got == sorted(got)
    assert set(got) == {str(first.id), str(second.id)}


def test_pagination_walks_all_rows_without_overlap(client, headers, make_opp) -> None:
    now = datetime.now(timezone.utc)
    created = [
        make_opp(stage="following", deadline=now + timedelta(seconds=60 + index))
        for index in range(25)
    ]
    first = _columns(client.get(BOARD, headers=headers()))["employee_followup"]
    assert len(first["items"]) == 20
    assert first["limit"] == 20
    assert first["total"] == 25
    assert first["next_cursor"]

    second_response = client.get(
        BOARD,
        headers=headers(),
        params=[("cursor", f"employee_followup:{first['next_cursor']}")],
    )
    second = _columns(second_response)["employee_followup"]
    assert len(second["items"]) == 5
    assert second["next_cursor"] is None

    seen = [c["id"] for c in first["items"]] + [c["id"] for c in second["items"]]
    assert len(seen) == len(set(seen)) == 25
    assert set(seen) == {str(o.id) for o in created}


def test_cursor_is_rejected_when_column_does_not_match(client, headers, make_opp) -> None:
    now = datetime.now(timezone.utc)
    for index in range(21):
        make_opp(stage="following", deadline=now + timedelta(seconds=60 + index))
    token = _columns(client.get(BOARD, headers=headers()))["employee_followup"]["next_cursor"]
    response = client.get(
        BOARD, headers=headers(), params=[("cursor", f"deal:{token}")]
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_cursor"


def test_malformed_cursor_is_422(client, headers) -> None:
    response = client.get(
        BOARD, headers=headers(), params=[("cursor", "deal:not-base64!!")]
    )
    assert response.status_code == 422


def test_duplicate_cursor_for_one_column_is_422(client, headers, make_opp) -> None:
    now = datetime.now(timezone.utc)
    for index in range(21):
        make_opp(stage="following", deadline=now + timedelta(seconds=60 + index))
    token = _columns(client.get(BOARD, headers=headers()))["employee_followup"]["next_cursor"]
    response = client.get(
        BOARD,
        headers=headers(),
        params=[
            ("cursor", f"employee_followup:{token}"),
            ("cursor", f"employee_followup:{token}"),
        ],
    )
    assert response.status_code == 422


def test_cursor_without_separator_is_422(client, headers) -> None:
    response = client.get(BOARD, headers=headers(), params=[("cursor", "garbage")])
    assert response.status_code == 422
