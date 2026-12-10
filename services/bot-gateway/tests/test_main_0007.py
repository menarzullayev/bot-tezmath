"""The bot's entry point: start-up order and shutdown (0008.11c, 0008.22, 0008.58)."""

import asyncio
import os
from collections.abc import Iterator
from typing import Any, cast

os.environ.setdefault("BOT_TOKEN", "123456:TEST-TOKEN-FOR-MAIN")
os.environ.setdefault("ANTHROPIC_API_KEY", "fake")

import pytest
from aiogram import Bot, Dispatcher

from tezmath_gateway.runtime import main as entry
from tezmath_gateway.runtime import probes
from tezmath_gateway.shared import observability
from tezmath_gateway.shared.config import Settings


class _Session:
    def __init__(self) -> None:
        self.closed = False

    async def close(self) -> None:
        self.closed = True


class FakeBot:
    def __init__(self) -> None:
        self.session = _Session()

    async def get_me(self, request_timeout: object = None) -> None:
        return None


class FakeDispatcher:
    def __init__(self, polling_error: Exception | None = None) -> None:
        self.polling_error = polling_error
        self.started = asyncio.Event()

    async def start_polling(self, bot: Any, drop_pending_updates: bool = False) -> None:
        self.started.set()
        if self.polling_error is not None:
            raise self.polling_error
        await asyncio.Event().wait()


def _settings(environment: str) -> Settings:
    return Settings(
        bot_token="123456:TEST-TOKEN-FOR-MAIN",
        anthropic_api_key="fake",
        webhook_secret="x" * 16,
        webhook_url="https://example.invalid",
        environment=environment,
        hc_ping_key="KEY",
        hc_slug="bot-tezmath-bot-gateway",
    )


@pytest.fixture
def order(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    events: list[str] = []

    async def start_probes(port: int) -> None:
        events.append(f"probes:{port}")
        return None

    class Heartbeat:
        def __init__(self) -> None:
            self.cancelled = False

    heartbeats: list[Heartbeat] = []

    def heartbeat_loop(key: Any, slug: str, *, check_db: Any, interval_s: Any = None) -> Any:
        events.append(f"heartbeat:{key}:{slug}")
        beat = Heartbeat()
        heartbeats.append(beat)

        async def run() -> None:
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                beat.cancelled = True
                raise

        return run()

    monkeypatch.setattr(probes, "start_probes", start_probes)
    monkeypatch.setattr(probes, "heartbeat_loop", heartbeat_loop)
    yield events
    events.append("done")


async def test_polling_starts_after_probes_and_heartbeat_and_shuts_down(
    order: list[str],
) -> None:
    bot = FakeBot()
    dp = FakeDispatcher()
    task = asyncio.create_task(
        entry._run(cast(Bot, bot), cast(Dispatcher, dp), _settings("development"))
    )
    await asyncio.wait_for(dp.started.wait(), timeout=5)
    assert order[:2] == ["probes:9120", "heartbeat:KEY:bot-tezmath-bot-gateway"]
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert bot.session.closed


async def test_shutdown_closes_the_bot_and_stops_the_heartbeat_when_polling_raises(
    order: list[str],
) -> None:
    bot = FakeBot()
    dp = FakeDispatcher(polling_error=RuntimeError("polling broke"))
    with pytest.raises(RuntimeError, match="polling broke"):
        await entry._run(cast(Bot, bot), cast(Dispatcher, dp), _settings("development"))
    assert bot.session.closed


async def test_production_uses_the_webhook_after_the_probes(
    monkeypatch: pytest.MonkeyPatch, order: list[str]
) -> None:
    calls: list[str] = []

    async def fake_webhook(bot: Any, dp: Any, settings: Settings) -> None:
        calls.append("webhook")

    monkeypatch.setattr(entry, "run_webhook", fake_webhook)
    bot = FakeBot()
    await entry._run(cast(Bot, bot), cast(Dispatcher, FakeDispatcher()), _settings("production"))
    assert calls == ["webhook"]
    assert bot.session.closed


def test_main_sets_up_sentry_before_running_the_bot(monkeypatch: pytest.MonkeyPatch) -> None:
    events: list[str] = []
    bot = FakeBot()
    dp = FakeDispatcher()

    def init_sentry(dsn: str, secrets: Any = ()) -> None:
        events.append("sentry")

    def run(coro: Any) -> None:
        events.append("run")
        coro.close()  # the bot is not started in this test

    monkeypatch.setattr(entry, "configure_logging", lambda level: events.append("logging"))
    monkeypatch.setattr(observability, "init_sentry", init_sentry)
    monkeypatch.setattr(entry, "build_bot", lambda token: bot)
    monkeypatch.setattr(entry, "build_container", lambda b: object())
    monkeypatch.setattr(entry, "build_dispatcher", lambda container: dp)
    monkeypatch.setattr(entry.asyncio, "run", run)
    entry.main()
    assert events == ["logging", "sentry", "run"]
