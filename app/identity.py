"""Signed identity header parsing.

The token is produced by the S2-IAM service, not by this ticket:

    X-Agent-Token: <agent_id>.<role>.<unix_ts>.<hex_hmac>
    hmac = HMAC-SHA256(IDENTITY_SIGNING_KEY, "<agent_id>|<role>|<ts>")

The role is carried inside the signed payload. Plaintext role headers left over
from earlier prototypes (X-Role, X-Agent-Id) are refused outright so a client
can never talk its way into a wider data scope.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from dataclasses import dataclass

from app.config import TOKEN_CLOCK_SKEW_SECONDS
from app.errors import AppError

ROLE_MEMBER_MANAGER = "member_manager"
ROLE_OPP_MANAGER = "opp_manager"
ROLE_SUPERVISOR = "supervisor"

SITE_WIDE_ROLES = frozenset({ROLE_OPP_MANAGER, ROLE_SUPERVISOR})
KNOWN_ROLES = frozenset({ROLE_MEMBER_MANAGER}) | SITE_WIDE_ROLES


@dataclass(frozen=True)
class Identity:
    agent_id: str
    role: str


def signature_for(agent_id: str, role: str, issued_at: int, key: str) -> str:
    payload = f"{agent_id}|{role}|{issued_at}".encode("utf-8")
    return hmac.new(key.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def build_token(agent_id: str, role: str, key: str, issued_at: int | None = None) -> str:
    stamp = int(time.time()) if issued_at is None else issued_at
    return f"{agent_id}.{role}.{stamp}.{signature_for(agent_id, role, stamp, key)}"


def parse_identity_token(
    raw: str | None,
    signing_key: str,
    now: int | None = None,
) -> Identity:
    if not raw:
        raise AppError(401, "unauthenticated", "X-Agent-Token is required")
    parts = raw.strip().rsplit(".", 3)
    if len(parts) != 4:
        raise AppError(401, "invalid_token", "X-Agent-Token is malformed")
    agent_id, role, stamp_raw, supplied_sig = parts
    if not agent_id or role not in KNOWN_ROLES:
        raise AppError(403, "role_not_allowed", "role is not allowed to read the board")
    try:
        issued_at = int(stamp_raw)
    except ValueError as exc:
        raise AppError(401, "invalid_token", "token timestamp is not an integer") from exc

    current = int(time.time()) if now is None else now
    if abs(current - issued_at) > TOKEN_CLOCK_SKEW_SECONDS:
        raise AppError(401, "token_expired", "token is outside the accepted clock window")

    expected = signature_for(agent_id, role, issued_at, signing_key)
    if not hmac.compare_digest(expected, supplied_sig):
        raise AppError(401, "invalid_signature", "token signature does not verify")
    return Identity(agent_id=agent_id, role=role)
