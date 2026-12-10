"""Runtime tests for the ai-solver worker: probes, heartbeat, task step, DB, Sentry."""

import asyncio
import json
import os
from contextlib import asynccontextmanager
from typing import Any

os.environ.setdefault("ANTHROPIC_API_KEY", "fake_key")
os.environ.setdefault("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost:5432/d")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379")

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from tezmath_ai_solver.runtime import health, worker
from tezmath_ai_solver.shared import db, observability

TOKEN = "123456789:AAEhBOweik6ad9cxl2dYqHcW3Ut6vnsM3Q"


async def _db_ok() -> bool:
    return True


class _Signal:
    def __init__(self, event: asyncio.Event) -> None:
        self._event = event

    def warning(self, *_args: object) -> None:
        self._event.set()


async def test_serve_binds_loopback_and_cleans_up():
    runner = await health.serve(0)
    try:
        assert next(iter(runner.sites)).name.startswith("http://127.0.0.1:")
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

    app = web.Application()
    app.router.add_get("/{key}/{slug}", ping)
    server = TestServer(app)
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
    assert "/KEY/slug?create=1" in hits


async def test_heartbeat_survives_unreachable_healthchecks(monkeypatch: pytest.MonkeyPatch):
    warned = asyncio.Event()
    monkeypatch.setattr(health, "HC_BASE", "http://127.0.0.1:1")
    monkeypatch.setattr(health, "HEARTBEAT_INTERVAL_S", 0.01)
    monkeypatch.setattr(health, "logger", _Signal(warned))
    task = asyncio.create_task(health.heartbeat_loop("KEY", "slug", check_db=_db_ok))
    await asyncio.wait_for(warned.wait(), 5)
    assert not task.done()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


class _FakeMessage:
    def __init__(self, body: bytes, channel: object) -> None:
        self.body = body
        self.channel = channel
        self.correlation_id = "corr-1"
        self.reply_to = "reply-queue"

    @asynccontextmanager
    async def process(self, requeue: bool = False):
        yield


class _FakeExchange:
    def __init__(self) -> None:
        self.published: list[dict[str, Any]] = []

    async def publish(self, message: Any, routing_key: str) -> None:
        self.published.append({"body": json.loads(message.body), "to": routing_key})


class _FakeChannel:
    def __init__(self) -> None:
        self.default_exchange = _FakeExchange()


class _Result:
    solution_text = "x = 2"
    latex_source = None
    model_used = "claude"
    tokens_used = 7


async def test_process_task_publishes_solution(monkeypatch: pytest.MonkeyPatch):
    channel = _FakeChannel()
    saved: dict[str, Any] = {}

    async def fake_solve(content: str, image: bytes | None, lang: str) -> _Result:
        assert (content, image, lang) == ("2x=4", None, "uz")
        return _Result()

    async def fake_save(**kwargs: Any) -> int:
        saved.update(kwargs)
        return 99

    monkeypatch.setattr(worker.solver, "solve", fake_solve)
    monkeypatch.setattr(worker, "save_solution", fake_save)
    body = json.dumps({"user_id": 1, "input_type": "text", "content": "2x=4"}).encode()
    await worker.process_task(_FakeMessage(body, channel))  # type: ignore[arg-type]
    assert channel.default_exchange.published[0]["body"]["solution_id"] == 99
    assert channel.default_exchange.published[0]["to"] == "reply-queue"
    assert saved["model"] == "claude"


async def test_process_task_reports_error_to_caller(monkeypatch: pytest.MonkeyPatch):
    channel = _FakeChannel()

    async def boom(*_a: Any) -> _Result:
        raise RuntimeError("provider down")

    monkeypatch.setattr(worker.solver, "solve", boom)
    body = json.dumps({"user_id": 1, "input_type": "text", "content": "?"}).encode()
    await worker.process_task(_FakeMessage(body, channel))  # type: ignore[arg-type]
    reply = channel.default_exchange.published[0]["body"]
    assert reply["error"] == "provider down"
    assert reply["solution_id"] == 0


async def test_main_wires_probes_heartbeat_and_queue(monkeypatch: pytest.MonkeyPatch):
    ready = asyncio.Event()

    class FakeQueue:
        async def consume(self, callback: object) -> None:
            assert callback is worker.process_task
            ready.set()

    class FakeChannel:
        async def set_qos(self, prefetch_count: int) -> None:
            assert prefetch_count == 4

        async def declare_queue(self, name: str, durable: bool) -> FakeQueue:
            assert (name, durable) == (worker.SOLVER_QUEUE, True)
            return FakeQueue()

    class FakeConnection:
        async def channel(self) -> FakeChannel:
            return FakeChannel()

    async def fake_connect(_url: str) -> FakeConnection:
        return FakeConnection()

    async def fake_heartbeat(key: str | None, slug: str, *, check_db: object, **_: object) -> None:
        await asyncio.Event().wait()

    monkeypatch.setattr(worker.aio_pika, "connect_robust", fake_connect)
    monkeypatch.setattr(worker.health, "heartbeat_loop", fake_heartbeat)
    monkeypatch.setattr(worker.settings, "health_port", 0)
    monkeypatch.setattr(worker.settings, "hc_ping_key", "KEY")
    monkeypatch.setattr(worker.settings, "hc_slug", "slug")

    task = asyncio.create_task(worker.main())
    await ready.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


async def test_get_engine_marks_db_up_and_down(monkeypatch: pytest.MonkeyPatch):
    from sqlalchemy.engine import make_url
    from sqlalchemy.exc import SQLAlchemyError

    from tezmath_ai_solver.shared import config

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
