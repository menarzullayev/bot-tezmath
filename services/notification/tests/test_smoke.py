"""Import/boot smoke checks for the notification worker (aio-pika, asyncpg, aiohttp)."""

import json
import os
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

os.environ.setdefault("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost:5432/d")
os.environ.setdefault("BOT_TOKEN", "123456:fake-token")

import pytest  # noqa: E402
import worker  # noqa: E402
from aiohttp import web  # noqa: E402
from aiohttp.test_utils import TestServer  # noqa: E402


def test_worker_exposes_queue_and_consumer():
    assert worker.BROADCAST_QUEUE == "notification.broadcast"
    assert callable(worker.process_broadcast)
    assert worker.TELEGRAM_API.endswith("/bot" + os.environ["BOT_TOKEN"])


@asynccontextmanager
async def _telegram(status, payload):
    """A local stand-in for api.telegram.org; yields the list of received requests."""
    seen = []

    async def handler(request):
        seen.append({"url": str(request.url), "body": await request.json()})
        return web.json_response(payload, status=status)

    app = web.Application()
    app.router.add_route("*", "/{tail:.*}", handler)
    async with TestServer(app) as server:
        with patch.object(worker, "TELEGRAM_API", str(server.make_url("/bot1:t"))):
            yield seen


@pytest.mark.asyncio
async def test_send_message_posts_to_telegram():
    async with _telegram(200, {"ok": True}) as seen:
        assert await worker.send_message(42, "hi") is True

    assert seen[0]["url"].endswith("/sendMessage")
    assert seen[0]["body"]["chat_id"] == 42


@pytest.mark.asyncio
async def test_send_message_reports_failure_status():
    async with _telegram(403, {"ok": False}):
        assert await worker.send_message(42, "hi") is False


@pytest.mark.asyncio
async def test_process_broadcast_sends_to_every_user():
    message = MagicMock()
    message.body = json.dumps({"message": "hello", "job_id": "j1"}).encode()
    message.process.return_value.__aenter__ = AsyncMock(return_value=None)
    message.process.return_value.__aexit__ = AsyncMock(return_value=False)

    conn = AsyncMock()
    conn.fetch = AsyncMock(return_value=[{"telegram_id": 1}, {"telegram_id": 2}])
    pool = MagicMock()
    pool.acquire.return_value.__aenter__ = AsyncMock(return_value=conn)
    pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)

    send = AsyncMock(return_value=True)
    with (
        patch.object(worker, "get_pool", AsyncMock(return_value=pool)),
        patch.object(worker, "send_message", send),
        patch.object(worker, "DELAY_BETWEEN_BATCHES", 0),
    ):
        await worker.process_broadcast(message)

    assert [c.args[0] for c in send.call_args_list] == [1, 2]
