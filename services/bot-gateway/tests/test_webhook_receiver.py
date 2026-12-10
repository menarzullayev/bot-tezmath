"""0008.58: webhook checks the secret token; only /webhook is public; probes stay on loopback."""

import pytest
from aiogram import Bot, Dispatcher
from aiogram.types import Message
from aiohttp.test_utils import TestClient, TestServer

from tezmath_gateway.runtime.probes import PROBE_HOST
from tezmath_gateway.runtime.probes import build_app as build_probe_app
from tezmath_gateway.runtime.webhook import (
    PUBLIC_HOST,
    build_webhook_app,
    validate_webhook_secret,
)

SECRET = "tezmath-test-secret_1"
UPDATE = {
    "update_id": 1,
    "message": {
        "message_id": 1,
        "date": 0,
        "chat": {"id": 1, "type": "private"},
        "from": {"id": 1, "is_bot": False, "first_name": "A"},
        "text": "hi",
    },
}


def _dispatcher(seen: list[str]) -> Dispatcher:
    dp = Dispatcher()

    @dp.message()
    async def record(message: Message) -> None:
        seen.append(message.text or "")

    return dp


@pytest.mark.asyncio
async def test_webhook_rejects_missing_or_wrong_secret_token():
    seen: list[str] = []
    app = build_webhook_app(_dispatcher(seen), Bot(token="123456:TEST"), SECRET)
    async with TestClient(TestServer(app)) as client:
        missing = await client.post("/webhook", json=UPDATE)
        wrong = await client.post(
            "/webhook", json=UPDATE, headers={"X-Telegram-Bot-Api-Secret-Token": "nope"}
        )
    assert missing.status == 401
    assert wrong.status == 401
    assert seen == []  # no update reached a handler


@pytest.mark.asyncio
async def test_webhook_accepts_correct_secret_and_dispatches():
    seen: list[str] = []
    app = build_webhook_app(_dispatcher(seen), Bot(token="123456:TEST"), SECRET)
    async with TestClient(TestServer(app)) as client:
        ok = await client.post(
            "/webhook", json=UPDATE, headers={"X-Telegram-Bot-Api-Secret-Token": SECRET}
        )
    assert ok.status == 200
    assert seen == ["hi"]


@pytest.mark.asyncio
async def test_public_app_serves_only_webhook_not_probes():
    app = build_webhook_app(_dispatcher([]), Bot(token="123456:TEST"), SECRET)
    async with TestClient(TestServer(app)) as client:
        health = await client.get("/health")
        metrics = await client.get("/metrics")
    assert health.status == 404
    assert metrics.status == 404


@pytest.mark.asyncio
async def test_probe_app_serves_health_and_no_webhook():
    async with TestClient(TestServer(build_probe_app())) as client:
        health = await client.get("/health")
        health_body = await health.json()
        webhook = await client.post("/webhook", json=UPDATE)
    assert health_body == {"status": "ok"}
    assert health.status == 200
    assert webhook.status == 404


def test_probes_bind_to_loopback_and_webhook_to_public_host():
    assert PROBE_HOST == "127.0.0.1"
    assert PUBLIC_HOST not in ("127.0.0.1", "localhost")


@pytest.mark.parametrize("secret", ["", "dev_secret"])
def test_placeholder_secret_is_refused(secret):
    with pytest.raises(RuntimeError):
        validate_webhook_secret(secret)


def test_real_secret_is_accepted():
    validate_webhook_secret(SECRET)
