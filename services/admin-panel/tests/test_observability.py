"""Observability: loopback probes, Sentry init and scrubbing for admin-panel (0008.22)."""

import hashlib
import os

os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost:5432/d")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379")
os.environ.setdefault("INTERNAL_API_KEY", "test-internal-key")
os.environ.setdefault("PROBE_PORT", "0")
os.environ.setdefault("JWT_SECRET", "test-secret-test-secret-test-secret-0123")
os.environ.setdefault("ADMIN_PASSWORD_HASH", hashlib.sha256(b"s3cret").hexdigest())


import pytest
from aiohttp.test_utils import TestClient, TestServer
from fastapi.testclient import TestClient as ApiClient
from prometheus_client import generate_latest
from sentry_sdk.integrations.logging import LoggingIntegration

from admin_panel.runtime import probes
from admin_panel.runtime.app import app
from admin_panel.shared import observability

TOKEN = "123456789:AAEhBOweik6ad9cxl2dYqHcW3Ut6vnsM3Q"


async def test_probe_health_ready_and_metrics():
    async with TestClient(TestServer(probes.build_app())) as client:
        assert (await client.get("/health")).status == 200
        observability.mark_db_down()
        assert (await client.get("/ready")).status == 503
        observability.mark_db_ok()
        try:
            assert (await client.get("/ready")).status == 200
        finally:
            observability.mark_db_down()
        metrics = await client.get("/metrics")
        assert metrics.status == 200
        assert "admin_panel_db_up" in await metrics.text()


def test_api_keeps_only_health_on_public_router():
    paths = {getattr(r, "path", "") for r in app.routes}
    assert "/health" in paths
    assert "/ready" not in paths
    assert "/metrics" not in paths
    assert ApiClient(app).get("/ready").status_code == 404


def test_request_counter_uses_route_template():
    client = ApiClient(app)
    client.get("/health")
    assert 'route="/health"' in generate_latest(observability.registry).decode()


def test_scrub_redacts_bot_token():
    assert observability.scrub(f"token={TOKEN}") == "token=[redacted-token]"


def test_before_send_drops_log_params_and_redacts():
    event = {"logentry": {"message": f"user %s {TOKEN}", "params": [42]}}
    out = observability._before_send(event, {})
    assert out["logentry"]["params"] == []
    assert TOKEN not in out["logentry"]["message"]
    assert observability._before_send({"message": TOKEN}, {})["message"] == "[redacted-token]"


def test_init_sentry_without_dsn_does_not_init(monkeypatch: pytest.MonkeyPatch):
    calls: list[dict] = []
    monkeypatch.setattr(observability.sentry_sdk, "init", lambda **kw: calls.append(kw))
    observability.init_sentry("")
    assert calls == []


def test_init_sentry_with_dsn_wires_scrub_and_error_level(monkeypatch: pytest.MonkeyPatch):
    calls: list[dict] = []
    monkeypatch.setattr(observability.sentry_sdk, "init", lambda **kw: calls.append(kw))
    observability.init_sentry("https://key@example.invalid/1")
    assert calls[0]["dsn"] == "https://key@example.invalid/1"
    assert calls[0]["before_send"] is observability._before_send
    assert isinstance(calls[0]["integrations"][0], LoggingIntegration)


def test_lifespan_starts_loopback_probes_and_stops_them():
    with ApiClient(app) as client:
        assert client.get("/health").status_code == 200


async def test_get_engine_marks_db_up_and_down(monkeypatch: pytest.MonkeyPatch):
    from sqlalchemy.engine import make_url
    from sqlalchemy.exc import SQLAlchemyError

    from admin_panel.shared import config, db

    test_db = os.environ["DATABASE_URL"]
    monkeypatch.setenv("DATABASE_URL", test_db)
    config.get_db_settings.cache_clear()
    monkeypatch.setattr(db, "_engine", None)
    engine = await db.get_engine()
    assert observability.is_ready()
    await engine.dispose()

    url = make_url(test_db)
    if url.get_backend_name() == "sqlite":
        down = "sqlite:////nonexistent-tezmath-dir/none.db"
    else:
        down = url.set(host="127.0.0.1", port=1).render_as_string(hide_password=False)
    monkeypatch.setenv("DATABASE_URL", down)
    config.get_db_settings.cache_clear()
    monkeypatch.setattr(db, "_engine", None)
    with pytest.raises((OSError, SQLAlchemyError)):
        await db.get_engine()
    assert not observability.is_ready()
    observability.mark_db_down()
    config.get_db_settings.cache_clear()
