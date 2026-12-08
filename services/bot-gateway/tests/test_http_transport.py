"""Transport contract against a real local HTTP server; independent of the HTTP library."""

import json
from contextlib import asynccontextmanager

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from tezmath_gateway.modules.premium.infrastructure import payment_http as payment_client
from tezmath_gateway.modules.premium.infrastructure.payment_http import PaymentHttpGateway
from tezmath_gateway.shared.config import get_settings


async def _create_order(**kwargs):
    return await PaymentHttpGateway().create_order(**kwargs)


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


ORDER = {"user_id": 7, "method": "payme", "amount": 1000, "period": "monthly"}


@pytest.mark.asyncio
async def test_order_request_and_result(monkeypatch):
    async with serving(reply(200, '{"order_id": 5}')) as (base, seen):
        monkeypatch.setattr(payment_client, "PAYMENT_SERVICE_URL", base)
        assert await _create_order(**ORDER) == {"order_id": 5}
    assert (seen[0]["method"], seen[0]["path"]) == ("POST", "/api/v1/orders")
    assert json.loads(seen[0]["body"]) == ORDER
    assert seen[0]["headers"]["X-Internal-Key"] == get_settings().internal_api_key


@pytest.mark.asyncio
@pytest.mark.parametrize("handler", FAILURES)
async def test_order_failures_return_none(monkeypatch, handler):
    async with serving(handler) as (base, seen):
        monkeypatch.setattr(payment_client, "PAYMENT_SERVICE_URL", base)
        assert await _create_order(**ORDER) is None
    assert all(s["path"] == "/api/v1/orders" for s in seen)
