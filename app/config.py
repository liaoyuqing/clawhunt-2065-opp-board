"""Runtime configuration.

Every setting is read from the process environment. There is deliberately no
fallback value: a missing or unusable variable aborts startup with ConfigError
so a half-configured instance can never serve traffic.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping


class ConfigError(RuntimeError):
    """Raised when a required environment variable is missing or unusable."""


# Business constants (not deployment configuration).
TOKEN_CLOCK_SKEW_SECONDS = 300
MIN_SIGNING_KEY_LENGTH = 32


@dataclass(frozen=True)
class Settings:
    database_url: str
    identity_signing_key: str


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    source = os.environ if env is None else env
    database_url = (source.get("DATABASE_URL") or "").strip()
    signing_key = (source.get("IDENTITY_SIGNING_KEY") or "").strip()

    missing = [
        name
        for name, value in (
            ("DATABASE_URL", database_url),
            ("IDENTITY_SIGNING_KEY", signing_key),
        )
        if not value
    ]
    if missing:
        raise ConfigError(
            "missing required environment variable(s): " + ", ".join(missing)
        )
    if not database_url.startswith("postgresql"):
        raise ConfigError("DATABASE_URL must point at PostgreSQL 16")
    if len(signing_key) < MIN_SIGNING_KEY_LENGTH:
        raise ConfigError(
            "IDENTITY_SIGNING_KEY must be at least "
            f"{MIN_SIGNING_KEY_LENGTH} characters"
        )
    return Settings(database_url=database_url, identity_signing_key=signing_key)


_cached: Settings | None = None


def get_settings() -> Settings:
    global _cached
    if _cached is None:
        _cached = load_settings()
    return _cached


def reset_settings_cache() -> None:
    """Test helper: forget the cached settings."""
    global _cached
    _cached = None
