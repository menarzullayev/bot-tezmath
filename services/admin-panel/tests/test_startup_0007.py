"""Start-up of the admin panel with and without monitoring settings (0008.22).

Monitoring must never stop the service from starting: with no DSN nothing is read beyond what the
service needed before; a DSN with a missing database URL still starts and simply has fewer secrets
to redact; with everything set the secrets are redacted.
"""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from admin_panel.runtime.app import app
from admin_panel.shared import config, observability

DSN = "https://public@o0.ingest.sentry.io/1"
DB_URL = "postgresql://app:start-up-password-0042@db.internal:5432/app"


@pytest.fixture(autouse=True)
def _fresh_settings() -> Iterator[None]:
    for read in (config.get_db_settings, config.get_auth_settings, config.get_broadcast_settings):
        read.cache_clear()
    yield
    for read in (config.get_db_settings, config.get_auth_settings, config.get_broadcast_settings):
        read.cache_clear()


@pytest.fixture
def recorded_init(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []

    def fake_init(dsn: str, secrets: Any = ()) -> None:
        calls.append({"dsn": dsn, "secrets": tuple(secrets)})

    monkeypatch.setattr(observability, "init_sentry", fake_init)
    return calls


def test_starts_with_no_dsn_and_no_database_url(
    monkeypatch: pytest.MonkeyPatch, recorded_init: list[dict[str, Any]]
) -> None:
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
    assert recorded_init == []  # no DSN: nothing is set up, nothing is read


def test_starts_with_a_dsn_and_no_database_url(
    monkeypatch: pytest.MonkeyPatch, recorded_init: list[dict[str, Any]]
) -> None:
    monkeypatch.setenv("SENTRY_DSN", DSN)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
    [call] = recorded_init
    assert call["dsn"] == DSN
    assert DB_URL not in call["secrets"]  # missing setting: no secret, not fatal


def test_with_everything_set_the_secrets_are_redacted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_init = observability.init_sentry

    def init_without_transport(dsn: str, secrets: Any = ()) -> None:
        # the real function, with no DSN so that no client is created: only the redaction is set
        real_init("", secrets=secrets)

    monkeypatch.setattr(observability, "init_sentry", init_without_transport)
    monkeypatch.setenv("SENTRY_DSN", DSN)
    monkeypatch.setenv("DATABASE_URL", DB_URL)
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
    redacted = observability._redact(f"could not connect to {DB_URL}")
    assert "start-up-password-0042" not in redacted
    assert "[redacted]" in redacted
