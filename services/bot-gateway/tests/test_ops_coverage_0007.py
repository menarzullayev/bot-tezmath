"""Operations code paths of the bot: probe endpoints, the non-2xx heartbeat ping, stopping the
heartbeat, the webhook start-up, and the database check's failure path (0008.11c, 0008.22)."""

import asyncio
from typing import Any, cast

import pytest
from aiogram import Dispatcher
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from tezmath_gateway.runtime import probes, webhook
from tezmath_gateway.shared import db, observability
from tezmath_gateway.shared.config import Settings


async def test_probe_ready_and_metrics_answer_on_the_probe_app() -> None:
    observability.mark_db_down()
    async with TestClient(TestServer(probes.build_app())) as client:
        assert (await client.get("/ready")).status == 503
        observability.mark_db_ok()
        observability.mark_telegram_ok()
        try:
            assert (await client.get("/ready")).status == 200
            metrics = await client.get("/metrics")
            assert metrics.status == 200
            assert "bot_gateway_db_up" in await metrics.text()
        finally:
            observability.mark_db_down()


async def test_a_non_2xx_ping_is_logged_and_does_not_raise() -> None:
    async def fail(_request: web.Request) -> web.Response:
        return web.Response(status=500)

    app = web.Application()
    app.router.add_get("/{tail:.*}", fail)
    server = TestServer(app)
    await server.start_server()
    try:
        await probes._send_ping(f"http://127.0.0.1:{server.port}/KEY/slug?create=1")
    finally:
        await server.close()


async def test_stop_heartbeat_waits_until_the_task_has_stopped() -> None:
    async def forever() -> None:
        await asyncio.Event().wait()

    task = asyncio.create_task(forever())
    await asyncio.sleep(0)
    await probes.stop_heartbeat(task)
    assert task.cancelled()


class _Session:
    async def close(self) -> None:
        return None


class _Bot:
    def __init__(self) -> None:
        self.webhook_set = asyncio.Event()
        self.session = _Session()

    async def set_webhook(self, **_kwargs: Any) -> None:
        self.webhook_set.set()


async def test_run_webhook_serves_and_sets_the_webhook(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(
        bot_token="123456:fake-token-for-tests",
        anthropic_api_key="fake",
        webhook_secret="x" * 16,
        webhook_url="https://example.invalid",
        webhook_port=0,
    )
    bot = _Bot()
    task = asyncio.create_task(webhook.run_webhook(cast(Any, bot), Dispatcher(), settings))
    await asyncio.wait_for(bot.webhook_set.wait(), timeout=5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


async def test_a_failing_database_check_is_not_ready(monkeypatch: pytest.MonkeyPatch) -> None:
    async def broken_engine() -> Any:
        raise ConnectionError("database unreachable")

    monkeypatch.setattr(db, "get_engine", broken_engine)
    assert await db.check_live() is False
    assert not observability.is_ready()


def test_init_sentry_without_a_dsn_keeps_the_secrets_for_redaction() -> None:
    key = "gateway-internal-key-0123456789"
    observability.init_sentry("", secrets=[key])
    assert key in observability._secrets
    assert observability._redact(f"header {key}") == "header [redacted]"
