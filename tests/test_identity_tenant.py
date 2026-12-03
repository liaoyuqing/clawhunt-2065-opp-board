from __future__ import annotations

import os
import time

import pytest

from app.identity import build_token

BOARD = "/api/opps/board"


def _error(response):
    return response.json()["error"]


def test_missing_token_is_rejected(client, headers) -> None:
    auth = headers()
    auth.pop("X-Agent-Token")
    response = client.get(BOARD, headers=auth)
    assert response.status_code == 401
    assert _error(response)["code"] == "unauthenticated"


def test_forged_signature_is_rejected(client, headers) -> None:
    auth = headers()
    token = auth["X-Agent-Token"]
    auth["X-Agent-Token"] = token[:-1] + ("0" if token[-1] != "0" else "1")
    response = client.get(BOARD, headers=auth)
    assert response.status_code == 401
    assert _error(response)["code"] == "invalid_signature"


def test_expired_token_is_rejected(client, headers) -> None:
    auth = headers(issued_at=int(time.time()) - 3600)
    response = client.get(BOARD, headers=auth)
    assert response.status_code == 401
    assert _error(response)["code"] == "token_expired"


def test_plaintext_role_header_is_rejected(client, headers) -> None:
    auth = headers()
    auth["X-Role"] = "supervisor"
    response = client.get(BOARD, headers=auth)
    assert response.status_code == 403
    assert _error(response)["code"] == "legacy_identity_header"


def test_plaintext_agent_header_is_rejected(client, headers) -> None:
    auth = headers()
    auth["X-Agent-Id"] = "agent-9999"
    response = client.get(BOARD, headers=auth)
    assert response.status_code == 403


def test_signed_token_with_unknown_role_is_rejected(client, headers) -> None:
    key = os.environ["IDENTITY_SIGNING_KEY"]
    auth = headers()
    auth["X-Agent-Token"] = build_token("agent-1001", "intern", key)
    response = client.get(BOARD, headers=auth)
    assert response.status_code == 403
    assert _error(response)["code"] == "role_not_allowed"


def test_missing_org_header_is_422(client, headers) -> None:
    auth = headers()
    auth.pop("X-Org-Id")
    response = client.get(BOARD, headers=auth)
    assert response.status_code == 422
    assert _error(response)["code"] == "validation_error"


def test_non_uuid_site_header_is_422(client, headers) -> None:
    auth = headers()
    auth["X-Site-Id"] = "not-a-uuid"
    response = client.get(BOARD, headers=auth)
    assert response.status_code == 422


def test_cross_site_query_is_404(client, headers) -> None:
    response = client.get(
        BOARD,
        headers=headers(),
        params={"site_id": "33333333-3333-4333-8333-333333333333"},
    )
    assert response.status_code == 404
    assert _error(response)["code"] == "site_not_found"
