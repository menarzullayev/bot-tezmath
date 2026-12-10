"""Runtime tests for the notification worker: probes, heartbeat, consume step, DB, Sentry."""

import asyncio
import os
from contextlib import asynccontextmanager
from typing import Any

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

os.environ.setdefault("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
os.environ.setdefault("BOT_TOKEN", "123456:fake_token_for_ci")
os.environ.setdefault("HEALTH_PORT", "0")

from tezmath_notification.runtime import health, worker
from tezmath_notification.shared import db, observability

TOKEN = "123456789:AAEhBOweik6ad9cxl2dYqHcW3Ut6vnsM3Q"


async def test_serve_binds_loopback_and_cleans_up():
    runner = await health.serve(0)
    try:
        site = next(iter(runner.sites))
        assert site.name.startswith("http://127.0.0.1:")
    finally:
        await runner.cleanup()


async def test_heartbeat_pings_healthchecks_until_cancelled(monkeypatch: pytest.MonkeyPatch):
    hits: list[str] = []
    enough = asyncio.Event()

    async def ping(request: web.Request) -> web.Response:
        hits.append(request.path_qs)
        if len(hits) >= 2:
            enough.set()
        return web.Response(status=500 if len(hits) == 1 else 200)

    server = TestServer(_ping_app(ping))
    await server.start_server()
    try:
        monkeypatch.setattr(health, "HC_BASE", f"http://127.0.0.1:{server.port}")
        monkeypatch.setattr(health, "HEARTBEAT_INTERVAL_S", 0.01)
        task = asyncio.create_task(health.heartbeat_loop("KEY", "slug", check_db=_db_ok))
        await enough.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    finally:
        await server.close()
    assert hits[0] == "/KEY/slug/start?create=1"
    assert hits[1] == "/KEY/slug?create=1"


async def _db_ok() -> bool:
    return True


def _ping_app(handler: Any) -> web.Application:
    app = web.Application()
    app.router.add_get("/{key}/{slug}", handler)
    app.router.add_get("/{key}/{slug}/{action}", handler)
    return app


async def test_heartbeat_survives_unreachable_healthchecks(monkeypatch: pytest.MonkeyPatch):
    warned = asyncio.Event()
    monkeypatch.setattr(health, "HC_BASE", "http://127.0.0.1:1")
    monkeypatch.setattr(health, "HEARTBEAT_INTERVAL_S", 0.01)
    monkeypatch.setattr(health, "logger", _Signal(warned))
    task = asyncio.create_task(health.heartbeat_loop("KEY", "slug", check_db=_db_ok))
    await asyncio.wait_for(warned.wait(), 5)  # first ping fails, the loop must keep running
    assert not task.done()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


class _Signal:
    def __init__(self, event: asyncio.Event) -> None:
        self._event = event

    def warning(self, *_args: object) -> None:
        self._event.set()


async def test_process_broadcast_runs_broadcast_inside_message_context(
    monkeypatch: pytest.MonkeyPatch,
):
    calls: list[tuple[bytes, dict[str, Any]]] = []
    acked: list[bool] = []

    class FakeMessage:
        body = b'{"text": "hi"}'

        @asynccontextmanager
        async def process(self):
            yield
            acked.append(True)

    async def fake_run(body: bytes, **kwargs: Any) -> None:
        calls.append((body, kwargs))

    monkeypatch.setattr(worker, "run_broadcast", fake_run)
    await worker.process_broadcast(FakeMessage())  # type: ignore[arg-type]
    assert calls[0][0] == b'{"text": "hi"}'
    assert calls[0][1]["load_recipients"] is worker._load_recipients
    assert calls[0][1]["send"] is worker.send_message
    assert acked == [True]


async def test_load_recipients_uses_pool(monkeypatch: pytest.MonkeyPatch):
    async def fake_pool() -> str:
        return "POOL"

    async def fake_fetch(pool: str) -> list[int]:
        assert pool == "POOL"
        return [1, 2]

    monkeypatch.setattr(worker, "get_engine", fake_pool)
    monkeypatch.setattr(worker, "fetch_recipient_ids", fake_fetch)
    assert await worker._load_recipients() == [1, 2]


async def test_main_wires_probes_heartbeat_and_queue(monkeypatch: pytest.MonkeyPatch):
    consumed: list[object] = []
    ready = asyncio.Event()

    class FakeQueue:
        async def consume(self, callback: object) -> None:
            consumed.append(callback)
            ready.set()

    class FakeChannel:
        async def set_qos(self, prefetch_count: int) -> None:
            assert prefetch_count == 1

        async def declare_queue(self, name: str, durable: bool) -> FakeQueue:
            assert durable is True
            return FakeQueue()

    class FakeConnection:
        async def channel(self) -> FakeChannel:
            return FakeChannel()

    async def fake_connect(_url: str) -> FakeConnection:
        return FakeConnection()

    async def fake_heartbeat(key: str, slug: str, **_kwargs: object) -> None:
        await asyncio.Event().wait()

    monkeypatch.setattr(worker.aio_pika, "connect_robust", fake_connect)
    monkeypatch.setattr(worker.health, "heartbeat_loop", fake_heartbeat)

    async def fake_check() -> bool:
        return True

    monkeypatch.setattr(worker.db, "check_live", fake_check)
    monkeypatch.setattr(worker.settings, "health_port", 0)
    monkeypatch.setattr(worker.settings, "hc_ping_key", "KEY")
    monkeypatch.setattr(worker.settings, "hc_slug", "slug")

    task = asyncio.create_task(worker.main())
    await ready.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert consumed == [worker.process_broadcast]


async def test_get_engine_marks_db_up_and_down(monkeypatch: pytest.MonkeyPatch):
    from sqlalchemy.engine import make_url
    from sqlalchemy.exc import SQLAlchemyError

    from tezmath_notification.shared import config

    test_db = os.environ["DATABASE_URL"]
    monkeypatch.setenv("DATABASE_URL", test_db)
    config.get_settings.cache_clear()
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
    config.get_settings.cache_clear()
    monkeypatch.setattr(db, "_engine", None)
    with pytest.raises((OSError, SQLAlchemyError)):
        await db.get_engine()
    assert not observability.is_ready()
    observability.mark_db_down()
    config.get_settings.cache_clear()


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


def test_init_sentry_with_dsn_wires_scrub(monkeypatch: pytest.MonkeyPatch):
    calls: list[dict] = []
    monkeypatch.setattr(observability.sentry_sdk, "init", lambda **kw: calls.append(kw))
    observability.init_sentry("https://key@example.invalid/1")
    assert calls[0]["dsn"] == "https://key@example.invalid/1"
    assert calls[0]["before_send"] is observability._before_send
