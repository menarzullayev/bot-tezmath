"""Transport contract against a real local HTTP server; independent of the HTTP library."""

import os

os.environ.setdefault("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost:5432/d")
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")

import json
from contextlib import asynccontextmanager

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from tezmath_ai_solver.modules.solving.infrastructure import renderer_client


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
async def test_render_posts_latex_and_returns_url(monkeypatch):
    async with serving(reply(200, '{"url": "https://img/1.png"}')) as (base, seen):
        monkeypatch.setattr(renderer_client.settings, "renderer_url", base)
        assert await renderer_client.render_latex("x^2") == "https://img/1.png"
    assert (seen[0]["method"], seen[0]["path"]) == ("POST", "/render")
    assert json.loads(seen[0]["body"]) == {"latex": "x^2"}
    assert seen[0]["headers"]["Content-Type"] == "application/json"


@pytest.mark.asyncio
@pytest.mark.parametrize("handler", FAILURES)
async def test_render_failures_return_none(monkeypatch, handler):
    async with serving(handler) as (base, seen):
        monkeypatch.setattr(renderer_client.settings, "renderer_url", base)
        assert await renderer_client.render_latex("x") is None
    assert all(s["path"] == "/render" for s in seen)


@pytest.mark.asyncio
async def test_render_unreachable_returns_none(monkeypatch):
    monkeypatch.setattr(renderer_client.settings, "renderer_url", "http://127.0.0.1:9")
    assert await renderer_client.render_latex("x") is None
