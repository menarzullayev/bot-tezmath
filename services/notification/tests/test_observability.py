"""Observability endpoints, heartbeat URL and scrubbing for the notification worker (0008.22)."""

from aiohttp.test_utils import TestClient, TestServer

from tezmath_notification.runtime.health import build_app, heartbeat_url
from tezmath_notification.shared import observability


async def test_health_is_always_ok():
    async with TestClient(TestServer(build_app())) as client:
        resp = await client.get("/health")
        assert resp.status == 200


async def test_ready_is_503_until_db_recorded_ok():
    observability.mark_db_down()
    async with TestClient(TestServer(build_app())) as client:
        assert (await client.get("/ready")).status == 503


async def test_ready_is_200_after_recorded_db_ok():
    observability.mark_db_ok()
    try:
        async with TestClient(TestServer(build_app())) as client:
            assert (await client.get("/ready")).status == 200
    finally:
        observability.mark_db_down()


async def test_metrics_endpoint_serves_prometheus_text():
    async with TestClient(TestServer(build_app())) as client:
        resp = await client.get("/metrics")
        assert resp.status == 200
        assert "notification_db_up" in await resp.text()


def test_heartbeat_url_creates_check_on_first_ping():
    assert heartbeat_url("KEY", "notification-worker") == (
        "https://hc-ping.com/KEY/notification-worker?create=1"
    )


def test_scrub_redacts_bot_token():
    token = "123456789:AAEhBOweik6ad9cxl2dYqHcW3Ut6vnsM3Q"
    assert observability.scrub(token) == "[redacted-token]"
