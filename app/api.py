"""HTTP surface for GET /api/opps/board."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_session
from app.errors import AppError
from app.identity import ROLE_MEMBER_MANAGER, SITE_WIDE_ROLES, parse_identity_token
from app.schemas import BoardResponse
from app.services.board import (
    PAGE_SIZE,
    BoardFilters,
    BoardScope,
    Cursor,
    build_board,
    decode_cursor,
)

router = APIRouter()


def _require_uuid(raw: str | None, name: str) -> uuid.UUID:
    if raw is None or not raw.strip():
        raise AppError(422, "validation_error", f"{name} header is required")
    try:
        return uuid.UUID(raw.strip())
    except ValueError as exc:
        raise AppError(422, "validation_error", f"{name} must be a UUID") from exc


def _parse_cursors(values: list[str] | None) -> dict[str, Cursor]:
    parsed: dict[str, Cursor] = {}
    for value in values or []:
        column, _, token = value.partition(":")
        if not column or not token:
            raise AppError(422, "invalid_cursor", "cursor must be '<column>:<token>'")
        if column in parsed:
            raise AppError(422, "invalid_cursor", "duplicate cursor for column")
        parsed[column] = decode_cursor(column, token)
    return parsed


@router.get("/api/opps/board", response_model=BoardResponse)
def read_board(
    x_org_id: Annotated[str | None, Header(alias="X-Org-Id")] = None,
    x_site_id: Annotated[str | None, Header(alias="X-Site-Id")] = None,
    x_agent_token: Annotated[str | None, Header(alias="X-Agent-Token")] = None,
    x_role: Annotated[str | None, Header(alias="X-Role")] = None,
    x_agent_id: Annotated[str | None, Header(alias="X-Agent-Id")] = None,
    site_id: Annotated[str | None, Query()] = None,
    owner: Annotated[str | None, Query()] = None,
    demand_type: Annotated[str | None, Query()] = None,
    origin: Annotated[str | None, Query()] = None,
    cursor: Annotated[list[str] | None, Query()] = None,
    session: Session = Depends(get_session),
) -> BoardResponse:
    if x_role is not None or x_agent_id is not None:
        raise AppError(
            403,
            "legacy_identity_header",
            "X-Role and X-Agent-Id are no longer accepted; use X-Agent-Token",
        )

    org_id = _require_uuid(x_org_id, "X-Org-Id")
    site_id_header = _require_uuid(x_site_id, "X-Site-Id")
    identity = parse_identity_token(
        x_agent_token, get_settings().identity_signing_key
    )

    if identity.role not in SITE_WIDE_ROLES and identity.role != ROLE_MEMBER_MANAGER:
        raise AppError(403, "role_not_allowed", "role is not allowed to read the board")

    if site_id is not None:
        scoped_site = _require_uuid(site_id, "site_id")
        if scoped_site != site_id_header:
            raise AppError(404, "site_not_found", "site is not available in this tenant")

    if identity.role == ROLE_MEMBER_MANAGER and owner and owner != identity.agent_id:
        raise AppError(
            403,
            "scope_forbidden",
            "member managers may only read cards they own",
        )

    scope = BoardScope(
        org_id=org_id,
        site_id=site_id_header,
        role=identity.role,
        agent_id=identity.agent_id,
    )
    filters = BoardFilters(
        owner=owner if identity.role in SITE_WIDE_ROLES else None,
        demand_type=demand_type,
        origin=origin,
    )
    return build_board(
        session=session,
        scope=scope,
        filters=filters,
        cursors=_parse_cursors(cursor),
        limit=PAGE_SIZE,
    )
