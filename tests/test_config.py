from __future__ import annotations

import pytest

from app.config import ConfigError, load_settings

GOOD_KEY = "unit-test-signing-key-0123456789abcdef"


def test_missing_database_url_is_fatal() -> None:
    with pytest.raises(ConfigError, match="DATABASE_URL"):
        load_settings({"IDENTITY_SIGNING_KEY": GOOD_KEY})


def test_missing_signing_key_is_fatal() -> None:
    with pytest.raises(ConfigError, match="IDENTITY_SIGNING_KEY"):
        load_settings({"DATABASE_URL": "postgresql+psycopg://u@h/db"})


def test_short_signing_key_is_fatal() -> None:
    with pytest.raises(ConfigError, match="at least 32"):
        load_settings(
            {
                "DATABASE_URL": "postgresql+psycopg://u@h/db",
                "IDENTITY_SIGNING_KEY": "too-short",
            }
        )


def test_valid_environment_is_accepted() -> None:
    settings = load_settings(
        {
            "DATABASE_URL": "postgresql+psycopg://u@h/db",
            "IDENTITY_SIGNING_KEY": GOOD_KEY,
        }
    )
    assert settings.database_url.endswith("/db")
    assert settings.identity_signing_key == GOOD_KEY
