"""Transport contract against a real local HTTP server; independent of the HTTP library."""

import os

os.environ.setdefault("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost:5432/d")
os.environ.setdefault("BOT_TOKEN", "123456:fake-token")

import json
from contextlib import asynccontextmanager

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from tezmath_notification.runtime import worker


@asynccontextmanager
async def serving(handler):
    seen = []

    async def record(request):
        seen.append(
            {
                "method": request.method,
                "path": request.path,
                "headers": dict(request.headers),
                "body": await request.read(),
            }
        )
        return await handler(request)

    app = web.Application()
    app.router.add_route("*", "/{tail:.*}", record)
    server = TestServer(app)
    await server.start_server()
    try:
        yield str(server.make_url("")).rstrip("/"), seen
    finally:
        await server.close()


def reply(status=200, text="", **headers):
    async def handler(_request):
        return web.Response(status=status, text=text, headers=headers, content_type="text/plain")

    return handler


async def drop(request):
    request.transport.close()
    return web.Response()


# every case in which the callers must get None
FAILURES = [
    reply(500, '{"url": "x"}'),
    reply(404, "{}"),
    reply(302, '{"url": "x"}', Location="/other"),
    reply(200, ""),
    reply(200, "<html>"),
    drop,
]


@pytest.mark.asyncio
async def test_send_message_request(monkeypatch):
    async with serving(reply(200, '{"ok": true}')) as (base, seen):
        monkeypatch.setattr(worker, "TELEGRAM_API", base + "/bot1:t")
        assert await worker.send_message(42, "hi *there*") is True
    assert (seen[0]["method"], seen[0]["path"]) == ("POST", "/bot1:t/sendMessage")
    assert json.loads(seen[0]["body"]) == {
        "chat_id": 42,
        "text": "hi *there*",
        "parse_mode": "Markdown",
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "handler",
    [reply(403, '{"ok": false}'), reply(500), reply(201), reply(302, Location="/x"), drop],
)
async def test_send_message_is_false_unless_200(monkeypatch, handler):
    async with serving(handler) as (base, seen):
        monkeypatch.setattr(worker, "TELEGRAM_API", base + "/bot1:t")
        assert await worker.send_message(42, "hi") is False
    assert all(s["path"] == "/bot1:t/sendMessage" for s in seen)


@pytest.mark.asyncio
async def test_send_message_unreachable_is_false(monkeypatch):
    monkeypatch.setattr(worker, "TELEGRAM_API", "http://127.0.0.1:9/bot1:t")
    assert await worker.send_message(42, "hi") is False
