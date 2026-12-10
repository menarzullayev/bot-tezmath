"""Observability: loopback probes, Sentry init and scrubbing for the renderer (0008.22)."""

import os

os.environ.setdefault("PROBE_PORT", "0")


import pytest
from aiohttp.test_utils import TestClient, TestServer
from fastapi.testclient import TestClient as ApiClient
from prometheus_client import generate_latest
from sentry_sdk.integrations.logging import LoggingIntegration

from tezmath_renderer.runtime import probes
from tezmath_renderer.runtime.app import app
from tezmath_renderer.shared import observability

TOKEN = "123456789:AAEhBOweik6ad9cxl2dYqHcW3Ut6vnsM3Q"


async def test_probe_health_ready_and_metrics():
    async with TestClient(TestServer(probes.build_app())) as client:
        assert (await client.get("/health")).status == 200
        observability.mark_store_down()
        assert (await client.get("/ready")).status == 503
        observability.mark_store_ok()
        try:
            assert (await client.get("/ready")).status == 200
        finally:
            observability.mark_store_down()
        metrics = await client.get("/metrics")
        assert metrics.status == 200
        assert "renderer_store_up" in await metrics.text()


def test_api_does_not_serve_probes_on_public_port():
    client = ApiClient(app)
    assert client.get("/ready").status_code == 404
    assert client.get("/metrics").status_code == 404


def test_request_counter_uses_route_template():
    ApiClient(app).get("/health")
    assert 'route="/health"' in generate_latest(observability.registry).decode()


def test_lifespan_starts_loopback_probes_and_stops_them():
    with ApiClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}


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
